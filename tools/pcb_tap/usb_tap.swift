// usb_tap.swift: log a USB controller's input reports on a Mac, each with the time the kernel received it.
//
// The no-solder tap (README "USB tap"): a DB15 Y splitter sends the stick to the supergun and to a USB converter
// (DaemonBite). This logs every change of the converter's reports; the video capture later places the board's frames
// against these times. Needs Apple's command line tools (`xcode-select --install`), nothing else:
//
//   swift usb_tap.swift --list                 the game controllers macOS sees
//   swift usb_tap.swift run1.tap               log the first controller found (Ctrl-C stops)
//   swift usb_tap.swift run1.tap DaemonBite    log the controller whose name contains "DaemonBite"
//
// Output (text): "# ..." header lines (start times, the device), then one line per changed report:
//   <ns> <report bytes in hex>
// ns: nanoseconds of the Mac's monotonic clock (mach_absolute_time) when the report arrived. Every report is
// compared with the previous one, so a converter that resends unchanged reports logs nothing extra. Each new state
// is also shown on the terminal, to check the buttons before a run.
import Foundation
import IOKit.hid

enum Tap {
    static var out: UnsafeMutablePointer<FILE>? = nil
    static var last: [UInt8] = []
    static var count = 0
    static var numer: UInt64 = 1, denom: UInt64 = 1
    static func ns(_ t: UInt64) -> UInt64 { t / denom * numer + t % denom * numer / denom }
}

var tb = mach_timebase_info_data_t()
mach_timebase_info(&tb)
Tap.numer = UInt64(tb.numer); Tap.denom = UInt64(tb.denom)

var args = Array(CommandLine.arguments.dropFirst())
let listOnly = args.first == "--list"
if listOnly { args.removeFirst() }
if !listOnly && args.isEmpty {
    FileHandle.standardError.write("usage: swift usb_tap.swift OUT.tap [name part] | --list\n".data(using: .utf8)!)
    exit(2)
}
let want = args.count > 1 ? args[1].lowercased() : nil

let mgr = IOHIDManagerCreate(kCFAllocatorDefault, IOOptionBits(kIOHIDOptionsTypeNone))
let matching: [[String: Any]] = [
    [kIOHIDDeviceUsagePageKey: kHIDPage_GenericDesktop, kIOHIDDeviceUsageKey: kHIDUsage_GD_Joystick],
    [kIOHIDDeviceUsagePageKey: kHIDPage_GenericDesktop, kIOHIDDeviceUsageKey: kHIDUsage_GD_GamePad],
]
IOHIDManagerSetDeviceMatchingMultiple(mgr, matching as CFArray)
let opened = IOHIDManagerOpen(mgr, IOOptionBits(kIOHIDOptionsTypeNone))
if opened != kIOReturnSuccess {
    print("could not open the USB input devices (IOReturn \(opened)). If macOS asks, allow the terminal under",
          "System Settings > Privacy & Security > Input Monitoring, then run this again.")
    exit(1)
}
let devices = (IOHIDManagerCopyDevices(mgr) as? Set<IOHIDDevice>) ?? []

func prop(_ d: IOHIDDevice, _ key: String) -> Any? { IOHIDDeviceGetProperty(d, key as CFString) }
func name(_ d: IOHIDDevice) -> String { (prop(d, kIOHIDProductKey) as? String) ?? "?" }
func num(_ d: IOHIDDevice, _ key: String) -> Int { (prop(d, key) as? Int) ?? 0 }

if listOnly || devices.isEmpty {
    if devices.isEmpty { print("no game controller found: is the converter plugged in?") }
    for d in devices {
        print(String(format: "%@  vendor %04x product %04x", name(d), num(d, kIOHIDVendorIDKey),
                     num(d, kIOHIDProductIDKey)))
    }
    exit(devices.isEmpty ? 1 : 0)
}

let chosen = devices.filter { want == nil || name($0).lowercased().contains(want!) }
    .sorted { name($0) < name($1) }
guard let dev = chosen.first else {
    print("no controller's name contains \"\(args[1])\"; --list shows them")
    exit(1)
}
if chosen.count > 1 { print("several controllers match; logging \"\(name(dev))\" (give a name part to choose)") }

guard let f = fopen(args[0], "w") else { print("cannot write \(args[0])"); exit(1) }
Tap.out = f
let size = max(num(dev, kIOHIDMaxInputReportSizeKey), 1)
var wall = timespec()
clock_gettime(CLOCK_REALTIME, &wall)
fputs("# usb_tap 1\n", f)
fputs(String(format: "# device \"%@\" vendor %04x product %04x report_size %d\n", name(dev),
             num(dev, kIOHIDVendorIDKey), num(dev, kIOHIDProductIDKey), size), f)
fputs("# start ns \(Tap.ns(mach_absolute_time())) wall \(wall.tv_sec).\(String(format: "%09ld", wall.tv_nsec))\n", f)
fflush(f)

let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: size)
let callback: IOHIDReportWithTimeStampCallback = { _, result, _, _, _, report, length, stamp in
    guard result == kIOReturnSuccess, let out = Tap.out else { return }
    let bytes = Array(UnsafeBufferPointer(start: report, count: length))
    if bytes == Tap.last { return }
    Tap.last = bytes
    Tap.count += 1
    let hex = bytes.map { String(format: "%02x", $0) }.joined()
    fputs("\(Tap.ns(stamp)) \(hex)\n", out)
    fflush(out)
    print("\(Tap.count)\t\(hex)")
}
IOHIDDeviceRegisterInputReportWithTimeStampCallback(dev, buffer, size, callback, nil)
IOHIDManagerScheduleWithRunLoop(mgr, CFRunLoopGetMain(), CFRunLoopMode.defaultMode.rawValue)

signal(SIGINT) { _ in
    if let out = Tap.out { fflush(out); fclose(out) }
    print("\nstopped after \(Tap.count) changes")
    exit(0)
}
print("logging \"\(name(dev))\" to \(args[0]); press each button once to check it shows here. Ctrl-C stops.")
CFRunLoopRun()
