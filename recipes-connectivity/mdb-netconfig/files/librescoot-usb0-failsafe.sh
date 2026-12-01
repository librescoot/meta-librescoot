#!/bin/sh
#
# Raise usb0 if vehicle-service never decided what to do with it.
#
# vehicle-service owns the link: 10-usb0.network leaves it administratively
# down, and vehicle-service either raises it (the keycard gate is open, so the
# recovery path has to stay reachable) or lets it track dashboard_power (the
# gate is closed). Either way it records the decision in system[usb0-gate].
#
# An empty field this far into the boot means it never got that far: dead,
# crash-looping slowly enough to never reach systemd's start limit, or wedged
# before the gate resolved. That is exactly when usb0 is the way back in, so
# raise it and say so loudly.
#
# A valkey that will not answer lands here too, with the same conclusion: a
# scooter whose Redis is down is not one to lock the recovery port on.

gate=$(redis-cli --raw hget system usb0-gate 2>/dev/null)

if [ -n "$gate" ]; then
    echo "usb0 gate is ${gate}, vehicle-service has the link"
    exit 0
fi

echo "No usb0 gate decision recorded, raising usb0 for recovery"
# Through the link unit when it is there, so the route monitor comes up with
# the link. Bootstrap images ship no ppp-link and keep the direct call.
systemctl start librescoot-dbc-link.service 2>/dev/null || ip link set usb0 up

# The PPP backup follows dashboard power, as vehicle-service syncs it on
# restart: pppd on ttymxc2 against an unpowered DBC reads a permanent break.
power=$(redis-cli --raw hget vehicle dashboard:power 2>/dev/null)
if [ "$power" = on ]; then
    echo "Dashboard is powered, starting the PPP backup link"
    systemctl start ppp-link.service 2>/dev/null || echo "No PPP backup link on this image"
fi
