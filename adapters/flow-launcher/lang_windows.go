//go:build windows

package main

import "syscall"

// uiLangID returns the Windows display language id (for example 0x0804 for Simplified Chinese).
func uiLangID() uint16 {
	r, _, _ := syscall.NewLazyDLL("kernel32.dll").NewProc("GetUserDefaultUILanguage").Call()
	return uint16(r)
}
