package main

// fnmatch reports whether name matches the glob pattern using GNU fnmatch
// semantics (flags 0), which is what GNU find's -name uses: '*' and '?'
// wildcards, '[...]' character classes ('!'/' ^' negation, a-z ranges, a
// leading ']' is literal), and backslash escaping outside bracket
// expressions. Matching is byte-wise, like find.
func fnmatch(pattern, name string) bool {
	pi, ni := 0, 0
	starP, starN := -1, -1
	for {
		switch {
		case pi < len(pattern) && pattern[pi] == '*':
			starP = pi
			starN = ni
			pi++
		case pi < len(pattern):
			adv, ok := matchToken(pattern[pi:], name[ni:])
			if ok {
				pi += adv
				ni++
			} else if !backtrack(&pi, &ni, &starP, &starN, len(name)) {
				return false
			}
		default: // pattern exhausted
			if ni == len(name) {
				return true
			}
			if !backtrack(&pi, &ni, &starP, &starN, len(name)) {
				return false
			}
		}
	}
}

// backtrack retries from the most recent '*', letting it absorb one more
// byte of name.
func backtrack(pi, ni *int, starP, starN *int, nameLen int) bool {
	if *starP >= 0 && *starN < nameLen {
		*starN++
		*ni = *starN
		*pi = *starP + 1
		return true
	}
	return false
}

// matchToken matches one pattern token (literal, '?', bracket expression,
// or backslash escape) against the first byte of s. Returns pattern bytes
// consumed and whether it matched.
func matchToken(pat, s string) (int, bool) {
	if len(s) == 0 {
		return 0, false
	}
	switch c := pat[0]; c {
	case '?':
		return 1, true
	case '[':
		end, neg, members := parseBracket(pat)
		if end == 0 {
			return 0, false // unterminated bracket never matches
		}
		return end, matchBracket(members, neg, s[0])
	case '\\':
		if len(pat) >= 2 {
			return 2, s[0] == pat[1]
		}
		return 1, s[0] == '\\'
	default:
		return 1, s[0] == c
	}
}

// parseBracket parses a bracket expression starting at pat[0]=='['.
// Returns the index just past the closing ']', the negation flag, and the
// member substring (negation marker and a leading literal ']' handled so the
// marker is not treated as a member). end==0 means unterminated.
func parseBracket(pat string) (int, bool, string) {
	i := 1
	neg := false
	if i < len(pat) && (pat[i] == '!' || pat[i] == '^') {
		neg = true
		i++
	}
	memberStart := i
	// A ']' immediately after '[' or '[!' is a literal member.
	if i < len(pat) && pat[i] == ']' {
		i++
	}
	for {
		if i >= len(pat) {
			return 0, false, ""
		}
		if pat[i] == ']' {
			return i + 1, neg, pat[memberStart:i]
		}
		// range "c1-c2" when '-' is between two members
		if i+2 < len(pat) && pat[i+1] == '-' && pat[i+2] != ']' {
			i += 3
		} else {
			i++
		}
	}
}

// matchBracket reports whether b is a member of the (already stripped)
// bracket contents. Inside brackets, backslash is literal (GNU fnmatch).
func matchBracket(class string, neg bool, b byte) bool {
	match := false
	for i := 0; i < len(class); {
		c := class[i]
		if i+2 < len(class) && class[i+1] == '-' {
			if b >= c && b <= class[i+2] {
				match = true
			}
			i += 3
		} else {
			if b == c {
				match = true
			}
			i++
		}
	}
	if neg {
		return !match
	}
	return match
}