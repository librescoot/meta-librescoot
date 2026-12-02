SUMMARY = "Librescoot DBC Display Dispatcher"
HOMEPAGE = "https://github.com/librescoot/dbc-dispatcher"
LICENSE = "CC-BY-NC-SA-4.0"
LIC_FILES_CHKSUM = "file://LICENSE;md5=444cf8f9f11901e2fa0b24a5562ca5fc"

SRC_URI = "git://github.com/librescoot/dbc-dispatcher.git;protocol=https;branch=main"
SRC_URI += " file://dbc-dispatcher.service"

SRCREV = "${AUTOREV}"
PV = "0.3.0+git"


DEPENDS = "systemd hiredis"

inherit systemd pkgconfig librescoot-version

RDEPENDS:${PN} += "scootui-qt curl ffmpeg"

FILES:${PN} += "/usr/lib/systemd/system/dbc-dispatcher.service"

SYSTEMD_SERVICE:${PN} = "dbc-dispatcher.service"
SYSTEMD_AUTO_ENABLE:${PN} = "enable"

do_compile() {
    cd ${S}
    VERSION=$(librescoot_version "${S}")

    ${CC} ${CFLAGS} ${LDFLAGS} \
        $(pkg-config --cflags libsystemd hiredis) \
        -DVERSION=\"${VERSION}\" \
        -o ${B}/dbc-dispatcher ${S}/src/main.c \
        $(pkg-config --libs libsystemd hiredis)
}

do_install() {
    install -d ${D}${bindir}
    install -d ${D}${systemd_system_unitdir}

    install -m 0755 ${B}/dbc-dispatcher ${D}${bindir}/dbc-dispatcher
    install -m 0644 ${UNPACKDIR}/dbc-dispatcher.service ${D}${systemd_system_unitdir}
}
