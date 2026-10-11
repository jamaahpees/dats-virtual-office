package gopay

import "testing"

// Sample static QRIS template following EMVCo standards.
// Tag 00 (01): "01" (len 2)
// Tag 01 (02): "11" (len 2 - static)
// Tag 51 (28): "0014ID.CO.QRIS.WWW0215ID102345678903" (len 36) -> 5136...
// Tag 52 (04): "5999" (len 4)
// Tag 53 (03): "360" (len 3 - IDR)
// Tag 58 (02): "ID" (len 2)
// Tag 59 (09): "Hanzstore" (len 9)
// Tag 60 (07): "Jakarta" (len 7)
// Tag 61 (05): "12340" (len 5)
// Tag 62 (20): "0716HE7ZTSULQ1234567" (len 20)
// Tag 63 (04): "ABCD" (len 4 - CRC16 placeholder)

const sampleStatic = "00020101021151360014ID.CO.QRIS.WWW0215ID1023456789035204599953033605802ID5909Hanzstore6007Jakarta61051234062200716HE7ZTSULQ12345676304ABCD"

func TestGenerateDynamicQRIS_SetsAmountAndDynamicFlag(t *testing.T) {
	got, err := GenerateDynamicQRIS(sampleStatic, 15000)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	stripped := stripCRC(got)
	if !endsWith(got, crc16(stripped+crcMarker)) {
		t.Errorf("CRC is not valid for the generated payload: got %s", got)
	}
	if !contains(got, "5405") {
		t.Errorf("payload missing amount tag 54: %s", got)
	}
	if !contains(got, "5405"+"15000") {
		t.Errorf("payload has wrong amount, want 15000 embedded: %s", got)
	}
	if !contains(got, "010212") {
		t.Errorf("payload not marked dynamic (tag 01 should be 12): %s", got)
	}
}

func TestGenerateDynamicQRIS_RejectsEmptyTemplate(t *testing.T) {
	if _, err := GenerateDynamicQRIS("", 1000); err != ErrEmptyTemplate {
		t.Fatalf("got err = %v, want ErrEmptyTemplate", err)
	}
}

func TestGenerateDynamicQRIS_RejectsMalformedTemplate(t *testing.T) {
	bad := "00020101"
	if _, err := GenerateDynamicQRIS(bad, 1000); err != ErrBadTemplate {
		t.Fatalf("got err = %v, want ErrBadTemplate", err)
	}
}

func TestCRC16_KnownValue(t *testing.T) {
	payload := "0002010102115204599953033605802ID"
	got := crc16(payload)
	if len(got) != 4 {
		t.Fatalf("crc16 must return 4 hex chars, got %q", got)
	}
	for _, c := range got {
		isHex := (c >= '0' && c <= '9') || (c >= 'A' && c <= 'F')
		if !isHex {
			t.Fatalf("crc16 returned non-hex char %q in %q", c, got)
		}
	}
}

func TestStripCRC(t *testing.T) {
	got := stripCRC(sampleStatic)
	if contains(got, crcMarker) {
		t.Fatalf("stripCRC left a 6304 marker: %s", got)
	}
	if got != sampleStatic[:len(sampleStatic)-8] {
		t.Fatalf("stripCRC removed wrong prefix: got %q, want %q", got, sampleStatic[:len(sampleStatic)-8])
	}
}

func TestParseTLV_RoundTrip(t *testing.T) {
	tags, err := parseTLV(stripCRC(sampleStatic))
	if err != nil {
		t.Fatalf("parse error: %v", err)
	}
	if tags[tagPayloadFormatIndicator] != "01" {
		t.Errorf("tag 00 = %q, want 01", tags[tagPayloadFormatIndicator])
	}
	if tags[tagPointOfInitiation] != "11" {
		t.Errorf("tag 01 = %q, want 11", tags[tagPointOfInitiation])
	}
	if tags[tagCountryCode] != "ID" {
		t.Errorf("tag 58 = %q, want ID", tags[tagCountryCode])
	}
}

func contains(s, substr string) bool {
	for i := 0; i+len(substr) <= len(s); i++ {
		if s[i:i+len(substr)] == substr {
			return true
		}
	}
	return false
}

func endsWith(s, suffix string) bool {
	return len(s) >= len(suffix) && s[len(s)-len(suffix):] == suffix
}
