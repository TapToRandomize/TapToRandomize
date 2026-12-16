package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestCksumVectors(t *testing.T) {
	dir := t.TempDir()
	empty := filepath.Join(dir, "empty")
	if err := os.WriteFile(empty, []byte{}, 0o644); err != nil {
		t.Fatal(err)
	}
	c, n, err := CksumFile(empty)
	if err != nil {
		t.Fatal(err)
	}
	if c != 4294967295 || n != 0 {
		t.Errorf("empty: got crc=%d size=%d, want 4294967295/0", c, n)
	}
	a := filepath.Join(dir, "a")
	if err := os.WriteFile(a, []byte("a"), 0o644); err != nil {
		t.Fatal(err)
	}
	c, n, _ = CksumFile(a)
	if c != 1220704766 || n != 1 {
		t.Errorf("\"a\": got crc=%d size=%d, want 1220704766/1", c, n)
	}
}

// TestWalkMatchesFind builds a synthetic tree and checks that walkFind yields
// the same paths, in the same order, as GNU find -name (readdir-order pre-order
// DFS, with find's path construction).
func TestWalkMatchesFind(t *testing.T) {
	dir := t.TempDir()
	mk := func(rel, content string) {
		p := filepath.Join(dir, rel)
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(p, []byte(content), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	mk("y.nes", "y")
	mk("a/w.nes", "w")
	mk("a/b/x.nes", "x")
	mk("c/z.nes", "z")
	mk("a/b/keep.sms", "k")

	pattern := "*.nes"
	got := walkFind(dir, []string{pattern})[pattern]

	out, err := exec.Command("find", dir, "-name", pattern).Output()
	if err != nil {
		t.Fatal(err)
	}
	var want []string
	for _, line := range strings.Split(strings.TrimSpace(string(out)), "\n") {
		if line != "" {
			want = append(want, line)
		}
	}
	if strings.Join(got, "\n") != strings.Join(want, "\n") {
		t.Errorf("walkFind != find\n got: %v\nwant: %v", got, want)
	}
}

// TestWalkDoubleSlashBase checks that a base ending in "//" is preserved in
// emitted paths exactly as find does.
func TestWalkDoubleSlashBase(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "q.nes"), []byte("q"), 0o644); err != nil {
		t.Fatal(err)
	}
	base := dir + "//"
	got := walkFind(base, []string{"*.nes"})["*.nes"]
	out, err := exec.Command("find", base, "-name", "*.nes").Output()
	if err != nil {
		t.Fatal(err)
	}
	want := strings.TrimSpace(string(out))
	if len(got) != 1 || got[0] != want {
		t.Errorf("double-slash base: got %v want %q", got, want)
	}
}

// TestWalkBaseParallelMatchesFind builds a multi-subdir tree and checks that
// walkBaseParallel yields the same paths, in the same order, as walkFind and
// GNU find -- proving the concurrent per-subdir walk preserves find's order.
func TestWalkBaseParallelMatchesFind(t *testing.T) {
	dir := t.TempDir()
	mk := func(rel, content string) {
		p := filepath.Join(dir, rel)
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(p, []byte(content), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	// Several subdirs, each with files and nested dirs, so ordering is non-trivial.
	mk("a/1.nes", "1")
	mk("a/sub/2.nes", "2")
	mk("b/3.nes", "3")
	mk("b/deep/x/y/4.nes", "4")
	mk("c/5.sms", "5")
	mk("top.nes", "t")

	pattern := "*.nes"
	got := walkBaseParallel(dir, []string{pattern}, 4)[pattern]
	sequential := walkFind(dir, []string{pattern})[pattern]

	out, err := exec.Command("find", dir, "-name", pattern).Output()
	if err != nil {
		t.Fatal(err)
	}
	var want []string
	for _, line := range strings.Split(strings.TrimSpace(string(out)), "\n") {
		if line != "" {
			want = append(want, line)
		}
	}

	if strings.Join(got, "\n") != strings.Join(sequential, "\n") {
		t.Errorf("walkBaseParallel != walkFind\n got: %v\nseq: %v", got, sequential)
	}
	if strings.Join(got, "\n") != strings.Join(want, "\n") {
		t.Errorf("walkBaseParallel != find\n got: %v\nwant: %v", got, want)
	}
}

// TestFnmatchBackslashEscapes checks GNU-fnmatch backslash handling against
// find for a pattern with escaped metacharacters (e.g. the Zillion glob).
func TestFnmatchBackslashEscapes(t *testing.T) {
	dir := t.TempDir()
	name := "Zillion (UE) [!].sms"
	if err := os.WriteFile(filepath.Join(dir, name), []byte("z"), 0o644); err != nil {
		t.Fatal(err)
	}
	pattern := `Zillion \(UE\) \[\!\].sms`

	// our matcher
	if !fnmatch(pattern, name) {
		t.Errorf("fnmatch(%q, %q) = false, want true", pattern, name)
	}
	// GNU find agrees
	out, err := exec.Command("find", dir, "-name", pattern).Output()
	if err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(string(out)) == "" {
		t.Errorf("find did not match %q (our fnmatch may diverge)", pattern)
	}
	// a non-matching name must not match
	if fnmatch(pattern, "Zillion (UE).sms") {
		t.Errorf("fnmatch matched a non-matching name")
	}
}

// TestFnmatchClasses checks bracket classes and negation.
func TestFnmatchClasses(t *testing.T) {
	cases := []struct {
		pattern, name string
		want          bool
	}{
		{"*[Ff]inal*.gb", "Final Fantasy.gb", true},
		{"*[Ff]inal*.gb", "final fantasy.gb", true},
		{"*[Ii][Ii][Ii]*.gb", "Final Fantasy III.gb", true},
		{"*[Ii][Ii][Ii]*.gb", "Final Fantasy.gb", false},
		{"*[3]*.gb", "Final Fantasy 3.gb", true},
		{"*[!I]*.gb", "Final Fantasy.gb", true}, // [!I] excludes only uppercase I; lowercase i matches
		{"*[!I]*.gb", "II.gb", false},           // all chars are I -> negated class fails
		{"*.nes", "a.nes", true},
		{"*.nes", "a.sms", false},
		{"a?c", "abc", true},
		{"a?c", "ac", false},
	}
	for _, c := range cases {
		if got := fnmatch(c.pattern, c.name); got != c.want {
			t.Errorf("fnmatch(%q, %q) = %v, want %v", c.pattern, c.name, got, c.want)
		}
	}
}
