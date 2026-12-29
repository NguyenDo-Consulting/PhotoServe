Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public class PassiveSerial {
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Auto)]
    static extern SafeFileHandle CreateFile(string lpFileName, uint dwDesiredAccess, uint dwShareMode, IntPtr lpSecurityAttributes, uint dwCreationDisposition, uint dwFlagsAndAttributes, IntPtr hTemplateFile);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool GetCommState(SafeFileHandle hFile, ref DCB lpDCB);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetCommState(SafeFileHandle hFile, ref DCB lpDCB);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool EscapeCommFunction(SafeFileHandle hFile, uint dwFunc);

    [StructLayout(LayoutKind.Sequential)]
    public struct DCB {
        public uint DCBlength;
        public uint BaudRate;
        public uint Flags;
        public ushort wReserved;
        public ushort XonLim;
        public ushort XoffLim;
        public byte ByteSize;
        public byte Parity;
        public byte StopBits;
        public sbyte XonChar;
        public sbyte XoffChar;
        public sbyte ErrorChar;
        public sbyte EofChar;
        public sbyte EvtChar;
        public ushort wReserved1;
    }

    public static FileStream Open(string portName, int baudRate) {
        var handle = CreateFile(@"\\.\" + portName, 0xC0000000, 0, IntPtr.Zero, 3, 0, IntPtr.Zero);
        if (handle.IsInvalid) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        DCB dcb = new DCB();
        dcb.DCBlength = (uint)Marshal.SizeOf(dcb);
        GetCommState(handle, ref dcb);
        dcb.BaudRate = (uint)baudRate;
        dcb.ByteSize = 8;
        dcb.Parity = 0;
        dcb.StopBits = 0;
        // Clear DTR (bits 4-5) and RTS (bits 12-13) control flags so Windows never asserts them
        dcb.Flags &= ~((3u << 4) | (3u << 12));
        SetCommState(handle, ref dcb);
        EscapeCommFunction(handle, 6); // CLRDTR
        EscapeCommFunction(handle, 4); // CLRRTS
        return new FileStream(handle, FileAccess.ReadWrite, 4096, false);
    }
}
"@

$stream = [PassiveSerial]::Open("COM5", 115200)
$reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)
$log = ".\frame_protocol.log"
Write-Host "Passively attached to COM5 (Win32 DTR/RTS locked OFF)... Press Ctrl+C to exit." -ForegroundColor Green
try {
    while ($true) {
        if ($stream.CanRead) {
            $line = $reader.ReadLine()
            if ($null -ne $line) {
                Write-Host $line
                Add-Content -Path $log -Value $line
            }
        }
    }
} finally {
    $reader.Dispose()
    $stream.Dispose()
}
