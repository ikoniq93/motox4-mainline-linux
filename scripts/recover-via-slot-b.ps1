$ErrorActionPreference = "Stop"

$code = @'
using System;
using System.Text;
using System.Runtime.InteropServices;

public class MotoWinUsbRecover {
    [StructLayout(LayoutKind.Sequential)]
    public struct USB_INTERFACE_DESCRIPTOR {
        public byte bLength, bDescriptorType, bInterfaceNumber, bAlternateSetting, bNumEndpoints, bInterfaceClass, bInterfaceSubClass, bInterfaceProtocol, iInterface;
    }
    [StructLayout(LayoutKind.Sequential)]
    public struct WINUSB_PIPE_INFORMATION {
        public int PipeType;
        public byte PipeId;
        public ushort MaximumPacketSize;
        public byte Interval;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr CreateFileW(string lpFileName, uint dwDesiredAccess, uint dwShareMode, IntPtr lpSecurityAttributes, uint dwCreationDisposition, uint dwFlagsAndAttributes, IntPtr hTemplateFile);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool CloseHandle(IntPtr hObject);
    [DllImport("winusb.dll", SetLastError = true)]
    public static extern bool WinUsb_Initialize(IntPtr DeviceHandle, out IntPtr InterfaceHandle);
    [DllImport("winusb.dll", SetLastError = true)]
    public static extern bool WinUsb_Free(IntPtr InterfaceHandle);
    [DllImport("winusb.dll", SetLastError = true)]
    public static extern bool WinUsb_QueryInterfaceSettings(IntPtr InterfaceHandle, byte AlternateInterfaceNumber, out USB_INTERFACE_DESCRIPTOR UsbAltInterfaceDescriptor);
    [DllImport("winusb.dll", SetLastError = true)]
    public static extern bool WinUsb_QueryPipe(IntPtr InterfaceHandle, byte AlternateInterfaceNumber, byte PipeIndex, out WINUSB_PIPE_INFORMATION PipeInformation);
    [DllImport("winusb.dll", SetLastError = true)]
    public static extern bool WinUsb_SetPipePolicy(IntPtr InterfaceHandle, byte PipeID, uint PolicyType, uint ValueLength, ref uint Value);
    [DllImport("winusb.dll", SetLastError = true)]
    public static extern bool WinUsb_ResetPipe(IntPtr InterfaceHandle, byte PipeID);
    [DllImport("winusb.dll", SetLastError = true)]
    public static extern bool WinUsb_WritePipe(IntPtr InterfaceHandle, byte PipeID, byte[] Buffer, uint BufferLength, out uint LengthTransferred, IntPtr Overlapped);
    [DllImport("winusb.dll", SetLastError = true)]
    public static extern bool WinUsb_ReadPipe(IntPtr InterfaceHandle, byte PipeID, byte[] Buffer, uint BufferLength, out uint LengthTransferred, IntPtr Overlapped);

    static string Run(IntPtr wusb, byte inPipe, byte outPipe, string cmd) {
        byte[] outBuf = new byte[64];
        byte[] raw = Encoding.ASCII.GetBytes(cmd);
        Array.Copy(raw, outBuf, raw.Length);
        uint written = 0;
        if (!WinUsb_WritePipe(wusb, outPipe, outBuf, 64, out written, IntPtr.Zero)) {
            return "Write err (" + Marshal.GetLastWin32Error() + ")";
        }
        StringBuilder sb = new StringBuilder();
        while (true) {
            byte[] inBuf = new byte[512];
            uint read = 0;
            if (!WinUsb_ReadPipe(wusb, inPipe, inBuf, 512, out read, IntPtr.Zero) || read == 0) break;
            string s = Encoding.ASCII.GetString(inBuf, 0, (int)read);
            sb.Append(s + " ");
            if (s.StartsWith("OKAY") || s.StartsWith("FAIL")) break;
        }
        return sb.ToString().Trim();
    }

    public static bool SwitchToSlotBAndReboot() {
        string path = @"\\?\USB#VID_22B8&PID_2E80#ZY225B3WRX#{f72fe0d4-cbcb-407d-8814-9ed673d0dd6b}";
        IntPtr hFile = CreateFileW(path, 0xC0000000u, 3, IntPtr.Zero, 3, 0x40000000u, IntPtr.Zero);
        if (hFile == new IntPtr(-1) || hFile == IntPtr.Zero) {
            Console.WriteLine("CreateFileW failed: " + Marshal.GetLastWin32Error());
            return false;
        }
        IntPtr wusb;
        if (!WinUsb_Initialize(hFile, out wusb)) {
            Console.WriteLine("WinUsb_Initialize failed: " + Marshal.GetLastWin32Error());
            CloseHandle(hFile);
            return false;
        }
        USB_INTERFACE_DESCRIPTOR desc;
        WinUsb_QueryInterfaceSettings(wusb, 0, out desc);
        byte inPipe = 0, outPipe = 0;
        for (byte i = 0; i < desc.bNumEndpoints; i++) {
            WINUSB_PIPE_INFORMATION pi;
            WinUsb_QueryPipe(wusb, 0, i, out pi);
            if ((pi.PipeId & 0x80) != 0) inPipe = pi.PipeId; else outPipe = pi.PipeId;
        }
        uint timeout = 2500;
        WinUsb_SetPipePolicy(wusb, inPipe, 3, 4, ref timeout);
        WinUsb_SetPipePolicy(wusb, outPipe, 3, 4, ref timeout);
        WinUsb_ResetPipe(wusb, inPipe);
        WinUsb_ResetPipe(wusb, outPipe);

        string r1 = Run(wusb, inPipe, outPipe, "set_active:b");
        Console.WriteLine("set_active:b 1 -> " + r1);
        string r2 = Run(wusb, inPipe, outPipe, "set_active:b");
        Console.WriteLine("set_active:b 2 -> " + r2);
        string r3 = Run(wusb, inPipe, outPipe, "reboot");
        Console.WriteLine("reboot 1       -> " + r3);
        string r4 = Run(wusb, inPipe, outPipe, "reboot");
        Console.WriteLine("reboot 2       -> " + r4);

        WinUsb_Free(wusb);
        CloseHandle(hFile);
        return (r3.Contains("OKAY") || r4.Contains("OKAY"));
    }
}
'@

Add-Type -TypeDefinition $code
$ok = [MotoWinUsbRecover]::SwitchToSlotBAndReboot()
Start-Sleep -Seconds 3
$stillFastboot = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -match 'VID_22B8&PID_2E80' }
if (-not $ok -and $stillFastboot) {
    Write-Host "NEED_RESTART_BOOTLOADER: Fastboot bulk pipe is still wedged from previous download attempt."
    exit 2
}

$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$imgPath = "c:\Users\edward\Documents\Antigravity\Linux Port to MotoX4\build\motox4-linux7.3-persistent-boot.img"
$imgLen = (Get-Item $imgPath).Length
if ($imgLen -lt 8388608 -or $imgLen -gt 30720000) {
    throw "Refusing to flash boot.img of invalid size $imgLen bytes (must be <= 30,720,000 bytes)."
}
$localHash = (Get-FileHash -Algorithm SHA256 $imgPath).Hash.ToLower()
Write-Host "Local boot.img ($imgLen bytes) SHA256: $localHash"

Write-Host "1. Waiting for LineageOS 22.1 ADB on Slot B..."
adb wait-for-device
if ($LASTEXITCODE -ne 0) { throw "adb wait-for-device failed ($LASTEXITCODE)" }
Start-Sleep -Seconds 4
adb root
if ($LASTEXITCODE -ne 0) { throw "adb root failed ($LASTEXITCODE)" }
adb wait-for-device
Start-Sleep -Seconds 2

Write-Host "2. Pushing and flashing persistent boot.img to boot_a..."
adb push $imgPath /data/local/tmp/boot_a_new.img
if ($LASTEXITCODE -ne 0) { throw "adb push failed ($LASTEXITCODE)" }
adb shell "dd if=/data/local/tmp/boot_a_new.img of=/dev/block/bootdevice/by-name/boot_a bs=4096 conv=fsync && rm -f /data/local/tmp/boot_a_new.img && sync"
if ($LASTEXITCODE -ne 0) { throw "dd to boot_a failed ($LASTEXITCODE)" }
$partHash = (adb shell "head -c $imgLen /dev/block/bootdevice/by-name/boot_a | sha256sum" | ForEach-Object { ($_ -split '\s+')[0] }).Trim().ToLower()
Write-Host "On-flash boot_a SHA256: $partHash"
if ($partHash -ne $localHash) {
    throw "Partition SHA256 mismatch! Expected $localHash, got $partHash (leaving Slot B active for safety)"
}

Write-Host "3. Verified SHA256! Activating Slot A and rebooting into Mainline Linux..."
adb shell "bootctl set-active-boot-slot 0 && sync"
if ($LASTEXITCODE -ne 0) { throw "bootctl set-active-boot-slot 0 failed ($LASTEXITCODE)" }
adb reboot
