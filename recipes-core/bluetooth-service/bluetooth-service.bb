SUMMARY = "Librescoot Bluetooth Service"
HOMEPAGE = "https://github.com/librescoot/bluetooth-service"
LICENSE = "CC-BY-NC-SA-4.0"
LIC_FILES_CHKSUM = "file://src/github.com/librescoot/bluetooth-service/LICENSE;md5=fb5d051e53001fdff7fec0f368f47190"

SRC_URI = "git://github.com/librescoot/bluetooth-service.git;protocol=https;branch=main;destsuffix=${GO_SRCURI_DESTSUFFIX}"
SRC_URI:append = " file://librescoot-bluetooth.service"
SRC_URI:append = " file://nrfupdate.py"
# Shipping a newer pair triggers an nRF DFU on every scooter that updates.
NRF_FW_VERSION = "v2.14.3-ls"
SRC_URI:append = " file://mdb-nrf52-bl-${NRF_FW_VERSION}.zip;unpack=0"
SRC_URI:append = " file://mdb-nrf52-app-${NRF_FW_VERSION}.zip;unpack=0"

SRCREV = "${AUTOREV}"


inherit librescoot-go systemd

GO_IMPORT = "github.com/librescoot/bluetooth-service"

GO_LINKSHARED = ""
GOBUILDFLAGS:remove = "-buildmode=pie"

FILES:${PN} += "/usr/lib/systemd/system/librescoot-bluetooth.service"
FILES:${PN} += "/usr/share/nrf-fw/nrfupdate.py"
FILES:${PN} += "/usr/share/nrf-fw/mdb-nrf52-bl-${NRF_FW_VERSION}.zip"
FILES:${PN} += "/usr/share/nrf-fw/mdb-nrf52-app-${NRF_FW_VERSION}.zip"

SYSTEMD_SERVICE:${PN} = "librescoot-bluetooth.service"
SYSTEMD_AUTO_ENABLE:${PN} = "enable"

do_install() {
    install -d ${D}${bindir}
    install -d ${D}${systemd_system_unitdir}
    install -d ${D}${datadir}/nrf-fw/

    install -m 0755 ${B}/bin/linux_arm/bluetooth-service ${D}${bindir}/
    install -m 0644 ${UNPACKDIR}/librescoot-bluetooth.service ${D}${systemd_system_unitdir}
    install -m 0644 ${UNPACKDIR}/nrfupdate.py ${D}${datadir}/nrf-fw/nrfupdate.py
    install -m 0644 ${UNPACKDIR}/mdb-nrf52-bl-${NRF_FW_VERSION}.zip ${D}${datadir}/nrf-fw/mdb-nrf52-bl-${NRF_FW_VERSION}.zip
    install -m 0644 ${UNPACKDIR}/mdb-nrf52-app-${NRF_FW_VERSION}.zip ${D}${datadir}/nrf-fw/mdb-nrf52-app-${NRF_FW_VERSION}.zip
}

