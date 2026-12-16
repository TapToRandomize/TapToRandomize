package main

import (
	"regexp"
	"strings"
)

// awkDirName emulates `awk -F '/' '{print $(NF-1)}'` on a path: the
// second-to-last '/'-separated field. With a single field (no '/'), awk
// prints $0 itself. awk -F '/' splits on every '/' (consecutive slashes
// yield empty fields; a leading slash yields an empty $1), which is exactly
// strings.Split's behavior.
func awkDirName(path string) string {
	parts := strings.Split(path, "/")
	if len(parts) == 1 {
		return path
	}
	return parts[len(parts)-2]
}

// awkSubStripLast emulates `awk -F '/' 'sub(FS $NF, x)'` where x is an
// uninitialized awk variable (empty replacement string): it replaces the
// leftmost match of the regex "/" + lastField with "". The regex is applied
// to the whole record ($0); on compile failure we fall back to a literal
// search (path components are rarely regex-special).
func awkSubStripLast(path string) string {
	parts := strings.Split(path, "/")
	last := parts[len(parts)-1]
	lit := "/" + last
	re, err := regexp.Compile(lit)
	if err != nil {
		idx := strings.Index(path, lit)
		if idx < 0 {
			return path
		}
		return path[:idx] + path[idx+len(lit):]
	}
	loc := re.FindStringIndex(path)
	if loc == nil {
		return path
	}
	return path[:loc[0]] + path[loc[1]:]
}

// awkGameDir emulates the two-stage BaseGameDir pipeline (two chained
// sub(FS $NF,x) strips, i.e. drop the last two '/'-separated components).
func awkGameDir(path string) string {
	return awkSubStripLast(awkSubStripLast(path))
}