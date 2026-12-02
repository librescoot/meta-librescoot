SUMMARY = "Librescoot Update Service"
HOMEPAGE = "https://github.com/librescoot/update-service"
LICENSE = "(AGPL-3.0-only | CC-BY-NC-SA-4.0)"
LIC_FILES_CHKSUM = "file://src/github.com/librescoot/update-service/LICENSE;md5=eb1e647870add0502f8f010b19de32af \
                    file://${COMMON_LICENSE_DIR}/CC-BY-NC-SA-4.0;md5=277261f4a7c6c099822f8f5cb0180da0"

SRC_URI = "git://github.com/librescoot/update-service.git;protocol=https;branch=main;destsuffix=${GO_SRCURI_DESTSUFFIX}"
SRC_URI += "file://mender-apply-delta.py"

SRCREV = "${AUTOREV}"


inherit librescoot-go systemd

RDEPENDS:${PN} += "zstd"
RDEPENDS:${PN}:append = "${@' hdiffpatch' if (d.getVar('LIBRESCOOT_VERSION') or '').startswith(('nightly-', 'testing-')) else ''}"

GO_IMPORT = "github.com/librescoot/update-service"

GO_LINKSHARED = ""
GOBUILDFLAGS:remove = "-buildmode=pie"

FILES:${PN} += "/usr/lib/systemd/system/librescoot-update.service"
FILES:${PN} += "/usr/bin/mender-apply-delta.py"
FILES:${PN} += "${datadir}/librescoot/ota-feed-v2"
FILES:${PN} += "${datadir}/librescoot/ota-supported-capabilities"

# MDB gets mdb service, DBC gets dbc service
SYSTEMD_SERVICE:${PN} = "librescoot-update.service"
SYSTEMD_AUTO_ENABLE:${PN} = "enable"

do_install() {
    install -d ${D}${bindir}
    install -d ${D}${systemd_system_unitdir}

    # Install binary
    install -m 0755 ${B}/bin/linux_arm/update-service ${D}${bindir}/
    install -m 0755 ${UNPACKDIR}/mender-apply-delta.py ${D}/usr/bin/

    # Only images built from a feed-aware updater source get the bridge marker.
    if [ -f ${B}/src/github.com/librescoot/update-service/packaging/ota-feed-v2 ]; then
        install -d ${D}${datadir}/librescoot
        printf 'v2\nrelease-%s\n' '${LIBRESCOOT_VERSION}' > ${D}${datadir}/librescoot/ota-feed-v2
        chmod 0644 ${D}${datadir}/librescoot/ota-feed-v2
    fi

    # Declares that this image's Mender decoder installs zstd payloads; the
    # updater offers zstd artifacts only when this and the zstd tool exist.
    install -d ${D}${datadir}/librescoot
    printf 'payload.zstd\n' > ${D}${datadir}/librescoot/ota-supported-capabilities
    chmod 0644 ${D}${datadir}/librescoot/ota-supported-capabilities
    
    # Install appropriate systemd service based on device type
    if [ "${MACHINE}" = "unu-mdb" ]; then
        install -m 0644 ${B}/src/github.com/librescoot/update-service/librescoot-update-mdb.service ${D}${systemd_system_unitdir}/librescoot-update.service
    elif [ "${MACHINE}" = "unu-dbc" ]; then
        install -m 0644 ${B}/src/github.com/librescoot/update-service/librescoot-update-dbc.service ${D}${systemd_system_unitdir}/librescoot-update.service
    fi
}
