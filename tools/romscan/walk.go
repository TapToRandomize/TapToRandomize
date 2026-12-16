package main

import (
	"fmt"
	"os"
	"strings"
	"sync"
	"sync/atomic"
)

type dirEntry struct {
	name  string
	isDir bool
}

// joinFindPath mirrors how GNU find builds child paths: append the name
// directly when the parent already ends with '/', otherwise insert a '/'.
// This preserves a double-slash base (e.g. "/media/fat/cifs/games//" when
// a base dir name is empty) exactly as find does, so emitted rom_path
// values stay byte-identical.
func joinFindPath(parent, name string) string {
	if strings.HasSuffix(parent, "/") {
		return parent + name
	}
	return parent + "/" + name
}

// readDirOrder returns directory entries in raw readdir order -- the order
// GNU find traverses them in. ok=false means the directory could not be
// read (find would silently produce no output for a missing/unreadable
// base, so we mirror that by yielding no candidates).
func readDirOrder(dir string) ([]dirEntry, bool) {
	f, err := os.Open(dir)
	if err != nil {
		return nil, false
	}
	defer f.Close()
	infos, err := f.Readdir(-1)
	if err != nil {
		return nil, false
	}
	out := make([]dirEntry, 0, len(infos))
	for _, fi := range infos {
		out = append(out, dirEntry{name: fi.Name(), isDir: fi.IsDir()})
	}
	return out, true
}

// walkFind performs a GNU-find-compatible pre-order DFS over base in raw
// readdir order, collecting for each pattern the paths of matching
// non-directory entries -- exactly the files that
// `find BASE -name PAT -exec cksum {} \;` would feed to cksum, in find's
// output order. Directories are always recursed into (find recurses into
// every subdir regardless of -name); matched directories are not candidates
// because cksum fails on them.
func walkFind(base string, patterns []string) map[string][]string {
	out := make(map[string][]string)
	walkDir(base, patterns, out)
	return out
}

func walkDir(dir string, patterns []string, out map[string][]string) {
	entries, ok := readDirOrder(dir)
	if !ok {
		return
	}
	for _, e := range entries {
		full := joinFindPath(dir, e.name)
		if !e.isDir {
			for _, p := range patterns {
				if fnmatch(p, e.name) {
					out[p] = append(out[p], full)
				}
			}
		}
		if e.isDir {
			walkDir(full, patterns, out)
		}
	}
}

// walkBaseParallel performs the same GNU-find-compatible traversal as walkFind
// but walks the base's immediate subdirectories concurrently. Each subtree's
// candidates are computed independently by walkDir (pre-order, raw readdir
// order), then concatenated in the base's raw readdir order -- so the emitted
// per-pattern sequence is byte-identical to walkFind / GNU find and parity is
// preserved. This is the lever for the large games/ base, whose sequential
// SMB walk dominates wall-clock time.
func walkBaseParallel(base string, patterns []string, jobs int) map[string][]string {
	entries, ok := readDirOrder(base)
	if !ok {
		return map[string][]string{}
	}
	// contributions[i] holds the per-pattern candidates contributed by entry i
	// (file inline, directory subtree walked in parallel). Each index is written
	// exactly once, so concurrent writes to distinct elements are race-free.
	contributions := make([]map[string][]string, len(entries))
	var wg sync.WaitGroup
	sem := make(chan struct{}, jobs)
	var active, maxActive int32
	for i, e := range entries {
		full := joinFindPath(base, e.name)
		if !e.isDir {
			m := make(map[string][]string, len(patterns))
			for _, p := range patterns {
				if fnmatch(p, e.name) {
					m[p] = append(m[p], full)
				}
			}
			contributions[i] = m
			continue
		}
		wg.Add(1)
		go func(i int, full string) {
			defer wg.Done()
			sem <- struct{}{}
			n := atomic.AddInt32(&active, 1)
			for {
				m := atomic.LoadInt32(&maxActive)
				if n <= m || atomic.CompareAndSwapInt32(&maxActive, m, n) {
					break
				}
			}
			sub := make(map[string][]string)
			walkDir(full, patterns, sub)
			contributions[i] = sub
			atomic.AddInt32(&active, -1)
			<-sem
		}(i, full)
	}
	wg.Wait()
	if os.Getenv("ROMSCAN_DEBUG") != "" {
		fmt.Fprintf(os.Stderr, "walk %s: entries=%d maxConcurrent=%d jobs=%d\n",
			base, len(entries), maxActive, jobs)
	}

	out := make(map[string][]string)
	for i := range entries {
		for p, paths := range contributions[i] {
			out[p] = append(out[p], paths...)
		}
	}
	return out
}
