package gopay

import "fmt"

// crc16 computes the CRC-CCITT (XModem variant) checksum used by the QRIS
// CRC tag: polynomial 0x1021, initial value 0xFFFF, no reflection, no final xor.
//
// The CRC is computed over the payload INCLUDING the literal "6304" tag,
// producing a 4-character uppercase hex string.
func crc16(payload string) string {
	var crc uint16 = 0xFFFF
	for i := 0; i < len(payload); i++ {
		crc ^= uint16(payload[i]) << 8
		for j := 0; j < 8; j++ {
			if crc&0x8000 != 0 {
				crc = (crc << 1) ^ 0x1021
			} else {
				crc <<= 1
			}
		}
	}
	return fmt.Sprintf("%04X", crc)
}
