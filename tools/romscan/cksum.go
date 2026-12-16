package main

import (
	"io"
	"os"
)

// cksumGen is the POSIX/GNU cksum generating polynomial
// (X^32 + X^26 + X^23 + X^22 + X^16 + X^12 + X^11 + X^10 + X^8 + X^7 +
// X^5 + X^4 + X^2 + X^1 + X^0) stored without the X^32 term, exactly as
// coreutils' crctab generator does. Verified against GNU coreutils 8.32
// (MiSTer) and uutils cksum 0.10.0: empty -> 4294967295, "a" -> 1220704766.
const cksumGen = 0x04C11DB7

var cksumTable = buildCksumTable()

func buildCksumTable() [256]uint32 {
	var r [8]uint32
	r[0] = cksumGen
	for i := 1; i < 8; i++ {
		if r[i-1]&(1<<31) != 0 {
			r[i] = (r[i-1] << 1) ^ cksumGen
		} else {
			r[i] = r[i-1] << 1
		}
	}
	var t [256]uint32
	for m := 0; m < 256; m++ {
		var rem uint32
		for i := 0; i < 8; i++ {
			if m&(1<<i) != 0 {
				rem ^= r[i]
			}
		}
		t[m] = rem
	}
	return t
}

// CksumFile computes the GNU/POSIX cksum of a file: an MSB-first CRC over
// the bytes (init 0), then the file length folded in byte-by-byte, then a
// bitwise NOT. This is what `cksum` prints as its first field, and what the
// setup script's rom_hash values are. Returns the checksum and size.
func CksumFile(path string) (uint32, int64, error) {
	f, err := os.Open(path)
	if err != nil {
		return 0, 0, err
	}
	defer f.Close()

	var crc uint32
	var length int64
	buf := make([]byte, 1<<16)
	for {
		n, rerr := f.Read(buf)
		for i := 0; i < n; i++ {
			crc = (crc << 8) ^ cksumTable[(crc>>24)^uint32(buf[i])]
		}
		length += int64(n)
		if rerr == io.EOF {
			break
		}
		if rerr != nil {
			return 0, 0, rerr
		}
	}
	// Fold the length in, exactly as coreutils' crc_sum_stream does.
	for n := length; n != 0; n >>= 8 {
		crc = (crc << 8) ^ cksumTable[((crc>>24)^uint32(n))&0xFF]
	}
	return ^crc, length, nil
}