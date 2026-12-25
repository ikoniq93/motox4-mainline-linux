$code = @"
using System;
using System.Text;
using System.Runtime.InteropServices;

public class MotoSlotB {
    [DllImport("AdbWinApi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr AdbEnumInterfaces(Guid class_id, bool exclude_not_present, bool exclude_removed, bool active_only);
    [DllImport("AdbWinApi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool AdbNextInterface(IntPtr adb_handle, byte[] info, ref uint size);
    [DllImport("AdbWinApi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr AdbCreateInterfaceByName(string interface_name);
    [DllImport("AdbWinApi.dll", SetLastError = true)]
    public static extern IntPtr AdbOpenDefaultBulkReadEndpoint(IntPtr adb_interface, int access_type, int sharing_mode);
    [DllImport("AdbWinApi.dll", SetLastError = true)]
    public static extern IntPtr AdbOpenDefaultBulkWriteEndpoint(IntPtr adb_interface, int access_type, int sharing_mode);
    [DllImport("AdbWinApi.dll", SetLastError = true)]
    public static extern bool AdbWriteEndpointSync(IntPtr adb_endpoint, byte[] buffer, uint bytes_to_write, ref uint bytes_written, uint time_out);
    [DllImport("AdbWinApi.dll", SetLastError = true)]
    public static extern bool AdbReadEndpointSync(IntPtr adb_endpoint, byte[] buffer, uint bytes_to_read, ref uint bytes_read, uint time_out);
    [DllImport("AdbWinApi.dll", SetLastError = true)]
    public static extern bool AdbCloseHandle(IntPtr adb_handle);

    public static string SetSlotB() {
        Guid usbGuid = new Guid("f72fe0d4-cbcb-407d-8814-9ed673d0dd6b");
        IntPtr enumH = AdbEnumInterfaces(usbGuid, true, true, true);
        byte[] buf = new byte[4096];
        uint sz = (uint)buf.Length;
        if (!AdbNextInterface(enumH, buf, ref sz)) { AdbCloseHandle(enumH); return "No Fastboot interface"; }
        AdbCloseHandle(enumH);
        string devName = Encoding.Unicode.GetString(buf, 20, (int)sz - 22).TrimEnd('\0');

        IntPtr ifc = AdbCreateInterfaceByName(devName);
        IntPtr rEp = AdbOpenDefaultBulkReadEndpoint(ifc, 0, 0);
        IntPtr wEp = AdbOpenDefaultBulkWriteEndpoint(ifc, 0, 0);

        byte[] outBuf = Encoding.ASCII.GetBytes("set_active:b");
        uint written = 0;
        AdbWriteEndpointSync(wEp, outBuf, (uint)outBuf.Length, ref written, 3000);

        StringBuilder sb = new StringBuilder();
        while (true) {
            byte[] inBuf = new byte[256];
            uint read = 0;
            if (!AdbReadEndpointSync(rEp, inBuf, 256, ref read, 3000) || read == 0) break;
            string resp = Encoding.ASCII.GetString(inBuf, 0, (int)read);
            sb.Append(resp + " ");
            if (resp.StartsWith("OKAY") || resp.StartsWith("FAIL")) break;
        }
        AdbCloseHandle(rEp);
        AdbCloseHandle(wEp);
        AdbCloseHandle(ifc);
        return sb.ToString().Trim();
    }
}
"@
Set-Location "c:\Users\edward\Documents\Antigravity\Linux Port to MotoX4\build\pt-r33\platform-tools"
Add-Type -TypeDefinition $code
Write-Host "set_active:b -> $([MotoSlotB]::SetSlotB())"
