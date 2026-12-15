# Single RPM package (`opendisplay`) for Fedora, built from an OpenDisplay
# `vX.Y.Z` release tag:
#
#   od-sender:   extends this desktop onto a receiver
#   od-receiver: turns this screen into a receiver
#
#   sudo dnf builddep opendisplay.spec
#   spectool -g -R opendisplay.spec
#   rpmbuild -ba opendisplay.spec
#
# Build flags (pass to both `dnf builddep` and `rpmbuild`):
#   --with fusion       enable RPM Fusion runtime recommendations/notes
#   --without sender    omit od-sender
#   --without receiver  omit od-receiver
#
# %%prep downloads crates from Cargo.lock, so enable network access during the
# build (`mock --enable-network` or "Enable internet access during builds" in
# Copr).

%bcond_without sender
%bcond_without receiver
%bcond_with fusion

%if %{without sender} && %{without receiver}
%{error:At least one of sender or receiver must be enabled}
%endif

# The cargo release profile handles LTO; GCC's would only reach OpenH264.
%global _lto_cflags %{nil}

Name:           opendisplay
# release-please sets Version in the release PR (release-please-config.json),
# so a release tag's spec names that tag. Keep the markers on their own lines:
# RPM takes a trailing comment as part of the value.
# x-release-please-start-version
Version:        1.36.0
# x-release-please-end
Release:        1%{?dist}
Summary:        Use phones, tablets and computers as extra displays
# OpenDisplay itself. Bundled crates and codecs are listed in
# THIRD-PARTY-LICENSES.txt.
License:        GPL-3.0-only
URL:            https://opendisplay.app
Source0:        https://github.com/peetzweg/opendisplay/archive/v%{version}/%{name}-%{version}.tar.gz

ExclusiveArch:  x86_64 aarch64

BuildRequires:  cargo
BuildRequires:  rust >= 1.85
BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  pkgconf-pkg-config
BuildRequires:  python3
BuildRequires:  desktop-file-utils
BuildRequires:  systemd-rpm-macros

%if %{with sender}
# Satisfied by ffmpeg-free-devel in Fedora or ffmpeg-devel with RPM Fusion.
BuildRequires:  pkgconfig(libavcodec)
BuildRequires:  pkgconfig(libavformat)
BuildRequires:  pkgconfig(libavutil)
BuildRequires:  pkgconfig(libswscale)
BuildRequires:  pkgconfig(libpipewire-0.3)
# bindgen for FFmpeg and PipeWire bindings
BuildRequires:  clang
BuildRequires:  clang-devel
%ifarch x86_64
# OpenH264 assembly for fallback encoding
BuildRequires:  nasm
%endif
%endif

%if %{with receiver}
BuildRequires:  pkgconfig(gtk4) >= 4.14
BuildRequires:  pkgconfig(gstreamer-1.0)
BuildRequires:  pkgconfig(gstreamer-allocators-1.0)
BuildRequires:  pkgconfig(gstreamer-app-1.0)
BuildRequires:  pkgconfig(gstreamer-gl-1.0)
BuildRequires:  pkgconfig(gstreamer-video-1.0)
# %%check: decode tests skip unless GStreamer plugins are present.
BuildRequires:  gstreamer1-plugins-base
BuildRequires:  gstreamer1-plugins-bad-free
%endif

Requires:       hicolor-icon-theme
%if %{with sender}
Recommends:     usbmuxd
%endif
%if %{with receiver}
# GStreamer plugins loaded dynamically at runtime: appsrc, decodebin3,
# glsinkbin, and h264parse.
Requires:       gstreamer1-plugins-base%{?_isa}
Requires:       gstreamer1-plugins-bad-free%{?_isa}
# H.264 decoder plugin available via Fedora's Cisco OpenH264 repository.
Recommends:     gstreamer1-plugin-openh264%{?_isa}
%if %{with fusion}
# Additional H.264 decoder plugin provided via RPM Fusion.
Recommends:     gstreamer1-plugin-libav%{?_isa}
%endif
%endif

%description
OpenDisplay turns iPhones, iPads, Android devices, Macs and Linux machines
into extra displays, over the local network or a USB cable.

Includes od-sender (extend a Wayland or X11 desktop onto another device) and
od-receiver (use this screen as an extra display via a GTK 4 window and
GStreamer). For H.264 decoding in od-receiver, install
gstreamer1-plugin-openh264%if %{with fusion} or gstreamer1-plugin-libav (with RPM Fusion)%endif
 if not already present, and clear ~/.cache/gstreamer-1.0 if GStreamer does
not detect a newly installed plugin.

# Keep the same build environment across sections so Cargo does not rebuild
# unnecessarily, while preserving debuginfo symbols for RPM debuginfo packages.
%global cargo_env %{expand:
%{?set_build_flags}
export RUSTFLAGS="%{?build_rustflags}%{!?build_rustflags:-Cdebuginfo=2}"
export CARGO_PROFILE_RELEASE_STRIP=none
export CARGO_HOME="%{_builddir}/%{name}-%{version}/.cargo-home"
export CARGO_TARGET_DIR=target
export OD_SENDER_VERSION="%{version}" OD_RECEIVER_VERSION="%{version}"
}
%global cargo_packages %{?with_sender:-p od-sender} %{?with_receiver:-p od-receiver}

%prep
%autosetup -n %{name}-%{version}
%{cargo_env}
(
  cd linux
  cargo fetch --locked
)

%build
%{cargo_env}
(
  cd linux
  cargo build --frozen --release %{?_smp_mflags} %{cargo_packages}
  export CARGO_NET_OFFLINE=true
%if %{with sender}
  python3 -I packaging/third-party-licenses.py . --package od-sender > ../THIRD-PARTY-LICENSES.sender.txt
%endif
%if %{with receiver}
  python3 -I packaging/third-party-licenses.py . --package od-receiver > ../THIRD-PARTY-LICENSES.receiver.txt
%endif
)

%install
%if %{with sender}
pkg=linux/packaging/arch/opendisplay-sender
install -Dpm755 linux/target/release/od-sender %{buildroot}%{_bindir}/od-sender
# As in packaging/tarball/install.sh: Exec=/ExecStart= must name the installed
# binary by its absolute path (KDE Plasma <= 6.7 lets only the program a
# desktop entry's Exec= names create outputs, compared by path).
sed "s#^Exec=/usr/bin/od-sender#Exec=%{_bindir}/od-sender#" $pkg/od-sender.desktop |
  install -Dm644 /dev/stdin %{buildroot}%{_datadir}/applications/od-sender.desktop
install -Dpm644 public/icon-256.png %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/od-sender.png
sed "s#^ExecStart=/usr/bin/od-sender#ExecStart=%{_bindir}/od-sender#" $pkg/od-sender@.service |
  install -Dm644 /dev/stdin %{buildroot}%{_userunitdir}/od-sender@.service
install -Dpm644 THIRD-PARTY-LICENSES.sender.txt \
  %{buildroot}%{_docdir}/%{name}/THIRD-PARTY-LICENSES.sender.txt
%endif
%if %{with receiver}
pkg=linux/packaging/arch/opendisplay-receiver
id=app.opendisplay.Receiver
install -Dpm755 linux/target/release/od-receiver %{buildroot}%{_bindir}/od-receiver
sed "s#^Exec=/usr/bin/od-receiver#Exec=%{_bindir}/od-receiver#" $pkg/$id.desktop |
  install -Dm644 /dev/stdin %{buildroot}%{_datadir}/applications/$id.desktop
install -Dpm644 public/icon-256.png %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/$id.png
sed "s#^ExecStart=/usr/bin/od-receiver#ExecStart=%{_bindir}/od-receiver#" $pkg/od-receiver.service |
  install -Dm644 /dev/stdin %{buildroot}%{_userunitdir}/od-receiver.service
install -Dpm644 THIRD-PARTY-LICENSES.receiver.txt \
  %{buildroot}%{_docdir}/%{name}/THIRD-PARTY-LICENSES.receiver.txt
%endif

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/*.desktop
# The rewrites in %%install must have hit: entries and units name the
# installed binaries.
%if %{with sender}
grep -q '^Exec=%{_bindir}/od-sender ' %{buildroot}%{_datadir}/applications/od-sender.desktop
grep -q '^ExecStart=%{_bindir}/od-sender ' %{buildroot}%{_userunitdir}/od-sender@.service
%endif
%if %{with receiver}
grep -qx 'Exec=%{_bindir}/od-receiver' %{buildroot}%{_datadir}/applications/app.opendisplay.Receiver.desktop
grep -qx 'ExecStart=%{_bindir}/od-receiver' %{buildroot}%{_userunitdir}/od-receiver.service
%endif
%{cargo_env}
(
  cd linux
  # Unit tests and loopback receiver test run without a compositor or network.
  cargo test --frozen --release %{?_smp_mflags} %{cargo_packages}
)

%post
%if %{with sender}
%systemd_user_post od-sender@.service
%endif
%if %{with receiver}
%systemd_user_post od-receiver.service
%endif

# No daemon-reload here: systemd's own file triggers on %%{_userunitdir}
# reload (and restart) user managers on install, upgrade and removal.
%preun
%if %{with sender}
%systemd_user_preun od-sender@.service
%endif
%if %{with receiver}
%systemd_user_preun od-receiver.service
%endif

%files
%license LICENSE
%doc PROTOCOL.md
%if %{with sender}
%doc %{_docdir}/%{name}/THIRD-PARTY-LICENSES.sender.txt
%{_bindir}/od-sender
%{_datadir}/applications/od-sender.desktop
%{_datadir}/icons/hicolor/256x256/apps/od-sender.png
%{_userunitdir}/od-sender@.service
%endif
%if %{with receiver}
%doc %{_docdir}/%{name}/THIRD-PARTY-LICENSES.receiver.txt
%{_bindir}/od-receiver
%{_datadir}/applications/app.opendisplay.Receiver.desktop
%{_datadir}/icons/hicolor/256x256/apps/app.opendisplay.Receiver.png
%{_userunitdir}/od-receiver.service
%endif

%changelog
* Tue Dec 15 2026 OpenDisplay contributors - 1.34.0-1
- Unify sender and receiver in one opendisplay package with --with fusion toggle