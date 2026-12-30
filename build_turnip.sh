#!/bin/bash -e

green='\033[0;32m'
red='\033[0;31m'
nocolor='\033[0m'
deps="git meson ninja patchelf unzip curl pip flex bison zip glslang glslangValidator"
workdir="$(pwd)/turnip_workdir"
ndkver="android-ndk-r29"
ndk="$workdir/$ndkver/toolchains/llvm/prebuilt/linux-x86_64/bin"
sdkver="34"
mesasrc="https://gitlab.freedesktop.org/mesa/mesa"
srcfolder="mesa"

run_all(){
	echo -e "${green}====== Begin building TU V${BUILD_VERSION}! ======${nocolor}"
	check_deps
	prepare_workdir

	build_lib_for_android main
}

check_deps(){
	echo "Checking system for required Dependencies ..."
	for deps_chk in $deps; do
		if command -v "$deps_chk" >/dev/null 2>&1 ; then
			echo -e "$green - $deps_chk found $nocolor"
		else
			echo -e "$red - $deps_chk not found, can't continue. $nocolor"
			deps_missing=1
		fi
	done

	if [ "$deps_missing" == "1" ]; then
		echo "Please install missing dependencies" && exit 1
	fi

	echo "Installing python Mako dependency..."
	pip install mako &> /dev/null || true
}

prepare_workdir(){
	echo "Preparing work directory..."
	mkdir -p "$workdir" && cd "$_"

	if [ "${SKIP_SOURCE_DOWNLOAD}" = "1" ]; then
		echo "Skipping NDK + Mesa download (reusing existing source)..."
		# Reset Mesa source to clean state before re-patching
		if [ -d "$srcfolder/.git" ]; then
			echo "Resetting Mesa source tree..."
			git -C "$srcfolder" checkout .
		fi
		return
	fi

	echo "Downloading android-ndk from google server..."
	curl -sL https://dl.google.com/android/repository/"$ndkver"-linux.zip --output "$ndkver"-linux.zip &> /dev/null

	echo "Extracting android-ndk..."
	unzip -q "$ndkver"-linux.zip &> /dev/null

	echo "Downloading mesa source..."
	git clone $mesasrc --depth=1 -b main $srcfolder

	# The combined workflow pins every leg to the commit its resolve job chose (unset = main HEAD).
	if [ -n "${MESA_COMMIT}" ] && [ "$(git -C $srcfolder rev-parse HEAD)" != "${MESA_COMMIT}" ]; then
		echo "Mesa main has moved past ${MESA_COMMIT}; checking out that commit..."
		git -C $srcfolder fetch --depth=1 origin "${MESA_COMMIT}"
		git -C $srcfolder checkout -q FETCH_HEAD
	fi
}

build_lib_for_android(){
	cd "$workdir/$srcfolder"
	echo "==== Building Mesa on $1 branch ===="

	# KGSL fixes every leg ships (patches/common/SOURCE); fails the build if one does not land.
	bash ../../patches/common/apply_common.sh . || { echo -e "${red}patches/common did not apply, aborting!${nocolor}"; exit 1; }

	# Apply optional patch series if EXTRA_PATCH is set (e.g. patches/tu8_kgsl_26.patch)
	if [ -n "$EXTRA_PATCH" ] && [ -f "../../$EXTRA_PATCH" ]; then
		echo "Applying patch series: $EXTRA_PATCH"
		patch -p1 -N --fuzz=4 < "../../$EXTRA_PATCH" || echo -e "${red}Warning: partial patch failures, continuing...${nocolor}"
	fi

	# Apply optional Python scripts if EXTRA_SCRIPT is set (colon-separated list)
	# freedreno_devices.py: reset if patch left it with syntax errors, then re-apply cleanly
	if [ -n "$EXTRA_SCRIPT" ]; then
		if ! python3 -c "compile(open('src/freedreno/common/freedreno_devices.py').read(),'f','exec')" 2>/dev/null; then
			echo -e "${red}freedreno_devices.py has syntax errors after patching — resetting${nocolor}"
			git checkout -- src/freedreno/common/freedreno_devices.py
		fi
		IFS=':' read -ra SCRIPTS <<< "$EXTRA_SCRIPT"
		for SCRIPT in "${SCRIPTS[@]}"; do
			if [ -f "../../$SCRIPT" ]; then
				echo "Running script: $SCRIPT"
				python3 "../../$SCRIPT" || { echo -e "${red}Script $SCRIPT failed, aborting!${nocolor}"; exit 1; }
			fi
		done
	fi

	# Preventive fixes for NDK r29 compilation
	sed -i 's/typedef const native_handle_t\* buffer_handle_t;/typedef void\* buffer_handle_t;/g' include/android_stub/cutils/native_handle.h || true
	sed -i 's/, hnd->handle/, (void \*)hnd->handle/g' src/util/u_gralloc/u_gralloc_fallback.c || true
	sed -i -E 's/([a-z_]+)->handle->/((const native_handle_t *)\1->handle)->/g' src/vulkan/runtime/vk_android.c || true

	mkdir -p "$workdir/bin"
	ln -sf "$ndk/clang" "$workdir/bin/cc"
	ln -sf "$ndk/clang++" "$workdir/bin/c++"
	export PATH="$workdir/bin:$ndk:$PATH"
	export CC=clang
	export CXX=clang++
	export AR=llvm-ar
	export RANLIB=llvm-ranlib
	export STRIP=llvm-strip
	export OBJDUMP=llvm-objdump
	export OBJCOPY=llvm-objcopy
	export LDFLAGS="-fuse-ld=lld"
	export CFLAGS="-D__ANDROID__ -Wno-error -Wno-deprecated-declarations -Wno-incompatible-pointer-types-discards-qualifiers -Wno-incompatible-pointer-types"
	export CXXFLAGS="-D__ANDROID__ -Wno-error -Wno-deprecated-declarations -Wno-incompatible-pointer-types-discards-qualifiers -Wno-incompatible-pointer-types"

	GITHASH=$(git rev-parse --short HEAD)

	# SYMBOLS_DIR (release legs): meson does not strip; the driver is stripped below with the same
	# llvm-strip call meson makes (no options), so the shipped file is unchanged byte for byte, and
	# the unstripped copy feeds the DriverLab names file.
	_strip=true; [ -n "${SYMBOLS_DIR:-}" ] && _strip=false

	echo "Generating build files..."
	cat <<EOF >"android-aarch64.txt"
[binaries]
ar = '$ndk/llvm-ar'
c = ['ccache', '$ndk/aarch64-linux-android$sdkver-clang']
cpp = ['ccache', '$ndk/aarch64-linux-android$sdkver-clang++', '-fno-exceptions', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables', '--start-no-unused-arguments', '-static-libstdc++', '--end-no-unused-arguments']
c_ld = '$ndk/ld.lld'
cpp_ld = '$ndk/ld.lld'
strip = '$ndk/llvm-strip'
pkg-config = ['env', 'PKG_CONFIG_LIBDIR=$ndk/pkg-config', '/usr/bin/pkg-config']

[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8'
endian = 'little'
EOF

	cat <<EOF >"native.txt"
[build_machine]
c = ['ccache', 'clang']
cpp = ['ccache', 'clang++']
ar = 'llvm-ar'
strip = 'llvm-strip'
c_ld = 'ld.lld'
cpp_ld = 'ld.lld'
system = 'linux'
cpu_family = 'x86_64'
cpu = 'x86_64'
endian = 'little'
EOF

	_mesa_opts=(
		-Dbuildtype=release
		-Dplatforms=android
		-Dvideo-codecs=
		-Dplatform-sdk-version="$sdkver"
		-Dandroid-stub=true
		-Dgallium-drivers=
		-Dvulkan-drivers=freedreno
		-Dvulkan-beta=true
		-Dfreedreno-kmds=kgsl
		-Degl=disabled
		-Dplatform-sdk-version=36
		-Dandroid-libbacktrace=disabled
	)
	meson setup build-android-aarch64 \
		--cross-file "android-aarch64.txt" \
		--native-file "native.txt" \
		--prefix /tmp/turnip-$1 \
		-Dstrip=$_strip \
		"${_mesa_opts[@]}" \
		--reconfigure

	echo "Compiling build files..."
	# First without a name for its shaders, then with the one that comes out of its own code
	# (.github/scripts/shader_id.py): only the driver's own files are compiled again.
	ninja -C build-android-aarch64
	_shader_id=$(python3 ../../.github/scripts/shader_id.py build-android-aarch64 . "$ndk/llvm-objcopy" "$workdir/shader-id.txt")
	[[ "$_shader_id" =~ ^[0-9a-f]{40}$ ]] || { echo -e "${red}no shader id${nocolor}"; exit 1; }
	echo "SHADER_ID $_shader_id"
	_mesa_opts+=("-Dtu-build-id=$_shader_id")
	meson configure build-android-aarch64 "-Dtu-build-id=$_shader_id"
	ninja -C build-android-aarch64 install

	if ! [ -f /tmp/turnip-$1/lib/libvulkan_freedreno.so ]; then
		echo -e "${red}Build failed!${nocolor}" && exit 1
	fi

	if [ -n "${SYMBOLS_DIR:-}" ]; then
		mkdir -p "$SYMBOLS_DIR"
		cp /tmp/turnip-$1/lib/libvulkan_freedreno.so "$SYMBOLS_DIR/unstripped.so"
		"$ndk/llvm-strip" /tmp/turnip-$1/lib/libvulkan_freedreno.so
		# A second build with -g, only for the source file and line of each function in the names
		# file. -g changes the order of some instructions, so this build is never shipped.
		sed "s|-clang'|-clang', '-g'|; s|-clang++'|-clang++', '-g'|" android-aarch64.txt > android-aarch64-g.txt
		if meson setup build-android-aarch64-g --cross-file android-aarch64-g.txt --native-file native.txt \
				--prefix /tmp/turnip-$1-g -Dstrip=false "${_mesa_opts[@]}" > "$SYMBOLS_DIR/g-setup.log" 2>&1 &&
			ninja -C build-android-aarch64-g src/freedreno/vulkan/libvulkan_freedreno.so > "$SYMBOLS_DIR/g-build.log" 2>&1; then
			cp build-android-aarch64-g/src/freedreno/vulkan/libvulkan_freedreno.so "$SYMBOLS_DIR/debug.so"
		else
			echo "warning: the -g build failed (see $SYMBOLS_DIR/g-*.log); the names file will have no source lines"
		fi
	fi

	echo "Making the archive..."
	cd /tmp/turnip-$1/lib

	_meta_name="${META_NAME:-Mesa Turnip v${BUILD_VERSION}-${GITHASH}}"
	_meta_desc="${META_DESC:-A6xx/A7xx Turnip driver from Mesa main (git ${GITHASH}). KGSL build. A8xx experimental.}"
	_zip_suffix="${BUILD_SUFFIX:+-${BUILD_SUFFIX}}"
	_zip_name="mesa-turnip-$1${_zip_suffix}-V${BUILD_VERSION}.zip"

	_mesa_vk_header="$workdir/$srcfolder/include/vulkan/vulkan_core.h"
	_vk_patch=$(grep '^#define VK_HEADER_VERSION ' "$_mesa_vk_header" | awk '{print $3}')
	_vk_minor=$(grep 'define TU_API_VERSION' "$workdir/$srcfolder/src/freedreno/vulkan/tu_device.cc" | grep -oP 'VK_MAKE_VERSION\(\s*[0-9]+,\s*\K[0-9]+')
	_driver_version="Vulkan 1.${_vk_minor}.${_vk_patch}"

	cat <<EOF >"meta.json"
{
  "schemaVersion": 1,
  "name": "${_meta_name}",
  "description": "${_meta_desc}",
  "author": "The412Banner",
  "packageVersion": "1",
  "vendor": "Mesa",
  "driverVersion": "${_driver_version}",
  "minApi": 28,
  "libraryName": "libvulkan_freedreno.so",
  "shaderId": "${_shader_id}"
}
EOF
	zip -q "/tmp/${_zip_name}" libvulkan_freedreno.so meta.json
	cd - > /dev/null

	if ! [ -f "/tmp/${_zip_name}" ]; then
		echo -e "${red}Failed to pack the archive!${nocolor}"
	else
		cp "/tmp/${_zip_name}" "$workdir/"
		echo -e "${green}Build completed successfully! → ${_zip_name}${nocolor}"
	fi
}

run_all
