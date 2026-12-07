//go:build !windows

package main

// uiLangID: Flow Launcher is Windows-only; other systems (CI, tests) get English.
func uiLangID() uint16 { return 0x0409 }
