package main

import (
	"flag"
	"fmt"
	"os"
	"os/exec"
	"path"
	"strconv"
	"strings"
	"sync"
	"time"
)

var (
	dirFlag = flag.String("dir", "/media/fat/Scripts",
		"scripts directory: cwd for randomizers/mbc and default output location")
	iniOut = flag.String("ini-out", "",
		"output randomizerlauncher.ini (default <dir>/randomizerlauncher.ini)")
	yamlOut = flag.String("yaml-out", "",
		"output randomizerlauncheryaml.ini (default <dir>/randomizerlauncheryaml.ini)")
	jobs = flag.Int("jobs", 8, "parallel base-dir walks")
)

func main() {
	flag.Parse()

	dir := *dirFlag
	iniPath := *iniOut
	if iniPath == "" {
		iniPath = path.Join(dir, "randomizerlauncher.ini")
	}
	yamlPath := *yamlOut
	if yamlPath == "" {
		yamlPath = path.Join(dir, "randomizerlauncheryaml.ini")
	}

	// Phase 1: resolve every base dir once (verbatim bash snippets, exact parity).
	t0 := time.Now()
	basedirValues := resolveBasedirs(dir)
	t1 := time.Now()

	// Phase 2: single-pass discovery. Group discover ops by resolved base path,
	// walk each unique base once (parallel across bases), collect matches for the
	// union of patterns used with that base.
	walkResults := walkAllBases(collectDiscoverBases(basedirValues), *jobs)
	t2 := time.Now()

	// cksum cache keyed by path so a ROM matched by several patterns is hashed once.
	cache := &cksumCache{}

	// Phase 3/4: emit both ini files in catalog order. catalogIni discovers use
	// locate_rom (single-quoted path); catalogYaml discovers use locate_rom_yaml
	// (raw path).
	emitCatalog(catalogIni, iniPath, dir, basedirValues, walkResults, cache, true)
	emitCatalog(catalogYaml, yamlPath, dir, basedirValues, walkResults, cache, false)
	t3 := time.Now()

	fmt.Fprintf(os.Stderr, "timing: basedirs=%s walk=%s emit=%s total=%s\n",
		t1.Sub(t0).Round(time.Millisecond), t2.Sub(t1).Round(time.Millisecond),
		t3.Sub(t2).Round(time.Millisecond), t3.Sub(t0).Round(time.Millisecond))
	fmt.Fprintf(os.Stderr, "wrote %s and %s\n", iniPath, yamlPath)
}

// resolveBasedirs runs each basedir op's verbatim bash snippet (with cwd=dir so
// randomizers/mbc resolves) and returns the computed value. Tolerates mbc
// segfaults on absent systems exactly as the setup script does.
func resolveBasedirs(dir string) map[string]string {
	values := map[string]string{}
	for _, o := range catalogIni {
		if o.kind != opBasedir {
			continue
		}
		values[o.key] = runSnippet(dir, o.snippet, o.key)
	}
	return values
}

func runSnippet(dir, snippet, key string) string {
	// Run the verbatim computation, then print the variable's exact value
	// (note the "$" so printf reads the variable, not the literal name).
	script := snippet + "\nprintf '%s' \"$" + key + "\""
	cmd := exec.Command("bash", "-c", script)
	cmd.Dir = dir
	out, err := cmd.Output()
	if err != nil {
		// A segfaulting mbc inside $(...) does not abort the script; stdout still
		// holds whatever printf emitted. Use it regardless.
		fmt.Fprintf(os.Stderr, "basedir %s: %v\n", key, err)
	}
	return string(out)
}

// resolveBase builds rom_base_path from the base variable names: join values
// with "/" and append a trailing "/". An empty value yields a "//" base, which
// find preserves in its output (mirrored by joinFindPath).
func resolveBase(names []string, values map[string]string) string {
	parts := make([]string, len(names))
	for i, nm := range names {
		parts[i] = values[nm]
	}
	return strings.Join(parts, "/") + "/"
}

// collectDiscoverBases maps each resolved base path to the set of patterns
// (primary + fallback) that discover ops using it need.
func collectDiscoverBases(values map[string]string) map[string]map[string]bool {
	basePatterns := map[string]map[string]bool{}
	add := func(o op) {
		b := resolveBase(o.base, values)
		if basePatterns[b] == nil {
			basePatterns[b] = map[string]bool{}
		}
		basePatterns[b][o.pattern] = true
		if o.fallback != "" {
			basePatterns[b][o.fallback] = true
		}
	}
	for _, o := range catalogIni {
		if o.kind == opDiscover {
			add(o)
		}
	}
	for _, o := range catalogYaml {
		if o.kind == opDiscover {
			add(o)
		}
	}
	return basePatterns
}

// walkAllBases walks each base once in readdir order (GNU-find compatible),
// in parallel across bases, returning base -> pattern -> matched file paths.
func walkAllBases(basePatterns map[string]map[string]bool, jobs int) map[string]map[string][]string {
	results := make(map[string]map[string][]string, len(basePatterns))
	var mu sync.Mutex
	var wg sync.WaitGroup

	sem := make(chan struct{}, jobs)
	for b, pats := range basePatterns {
		wg.Add(1)
		go func(b string, pats map[string]bool) {
			defer wg.Done()
			sem <- struct{}{}
			pl := make([]string, 0, len(pats))
			for p := range pats {
				pl = append(pl, p)
			}
			// Parallel within each base too (immediate subdirs concurrently),
			// order-preserving, so the big games/ base is the fast path.
			res := walkBaseParallel(b, pl, jobs)
			mu.Lock()
			results[b] = res
			mu.Unlock()
			<-sem
		}(b, pats)
	}
	wg.Wait()
	return results
}

// cksumCache memoizes POSIX cksum per path.
type cksumCache struct {
	mu     sync.Mutex
	byPath map[string]uint32
}

func (c *cksumCache) get(p string) (uint32, bool) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if v, ok := c.byPath[p]; ok {
		return v, true
	}
	v, _, err := CksumFile(p)
	if err != nil {
		return 0, false
	}
	if c.byPath == nil {
		c.byPath = map[string]uint32{}
	}
	c.byPath[p] = v
	return v, true
}

// emitCatalog writes one ini file by interpreting ops in order. quoted selects
// locate_rom (single-quoted path, ini) vs locate_rom_yaml (raw path, yaml).
func emitCatalog(ops []op, outPath, dir string, values map[string]string,
	walkResults map[string]map[string][]string, cache *cksumCache, quoted bool) {

	buf := &strings.Builder{}
	for _, o := range ops {
		switch o.kind {
		case opMV:
			// Rename the current output to .prev if it exists; skip silently
			// otherwise (matches bash mv failing on a missing source).
			src := outPath
			dst := path.Join(path.Dir(outPath), o.dst)
			if _, err := os.Stat(src); err == nil {
				_ = os.Rename(src, dst)
			}
		case opTruncate:
			buf.Reset()
			buf.WriteString(o.text)
			buf.WriteByte('\n')
		case opStatic:
			buf.WriteString(o.text)
			buf.WriteByte('\n')
		case opBasedir:
			buf.WriteString(o.key)
			buf.WriteByte('=')
			buf.WriteString(values[o.key])
			buf.WriteByte('\n')
		case opDiscover:
			p := discoverPath(o, values, walkResults, cache)
			buf.WriteString(o.key)
			buf.WriteByte('=')
			switch {
			case p == "":
				// No ROM found: bash echoes the empty found_rom_path verbatim,
				// never run through the locate_rom quoter.
			case quoted:
				buf.WriteString(quoteSingle(p))
			default:
				buf.WriteString(normalizePath(p))
			}
			buf.WriteByte('\n')
		}
	}
	if err := os.WriteFile(outPath, []byte(buf.String()), 0o644); err != nil {
		fmt.Fprintf(os.Stderr, "write %s: %v\n", outPath, err)
		os.Exit(1)
	}
}

// discoverPath picks the ROM path for a discover op, mirroring locate_rom:
// walk matches in find order; if rom_hash is set, take the first whose cksum
// matches; else take the first match. Falls back to the fallback pattern when
// nothing was found (FFL3-style retry).
func discoverPath(o op, values map[string]string,
	walkResults map[string]map[string][]string, cache *cksumCache) string {

	b := resolveBase(o.base, values)
	if p := pick(o.pattern, o.hash, b, walkResults, cache); p != "" {
		return p
	}
	if o.fallback != "" {
		if p := pick(o.fallback, o.hash, b, walkResults, cache); p != "" {
			return p
		}
	}
	return ""
}

func pick(pattern, hash, base string,
	walkResults map[string]map[string][]string, cache *cksumCache) string {

	paths := walkResults[base][pattern]
	if hash == "" {
		// No hash: bash cksums every match but picks the first readable one.
		// As root on MiSTer all are readable, so the first match is correct.
		if len(paths) > 0 {
			return paths[0]
		}
		return ""
	}
	for _, p := range paths {
		c, ok := cache.get(p)
		if !ok {
			continue // unreadable: cksum failed, bash skips it too
		}
		if strconv.FormatUint(uint64(c), 10) == hash {
			return p
		}
	}
	return ""
}

// normalizePath mirrors the bash awk field-reconstruction: split on whitespace
// runs and rejoin with single spaces (collapsing internal multiple spaces).
func normalizePath(p string) string {
	return strings.Join(strings.Fields(p), " ")
}

// quoteSingle wraps a path in single quotes, escaping embedded single quotes
// with the shell '\” idiom, matching the setup script's locate_rom sed.
func quoteSingle(p string) string {
	return "'" + strings.ReplaceAll(p, "'", "'\\''") + "'"
}
