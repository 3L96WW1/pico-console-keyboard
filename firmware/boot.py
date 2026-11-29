import usb_hid
import usb_cdc

# Expose a keyboard (no mouse) plus a second CDC port for the host bridge.
usb_hid.enable((usb_hid.Device.KEYBOARD,))
usb_cdc.enable(console=True, data=True)
