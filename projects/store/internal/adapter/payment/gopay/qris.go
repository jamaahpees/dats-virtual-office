package gopay

import (
	"errors"
	"fmt"
	"strconv"
	"strings"
)

// ----------------------------------------------------------------------------
// EMVCo QRIS — static template -> dynamic QRIS with a custom nominal
// ----------------------------------------------------------------------------

// QRIS template tags (EMVCo / Bank Indonesia QRIS spec)
const (
	tagPayloadFormatIndicator = "00"
	tagPointOfInitiation      = "01"
	tagMerchantAccountInfo    = "26"
	tagMerchantCategoryCode   = "52"
	tagTransactionCurrency    = "53"
	tagTransactionAmount      = "54"
	tagCountryCode            = "58"
	tagMerchantName           = "59"
	tagMerchantCity           = "60"
	tagPostalCode             = "61"
	tagAdditionalData         = "62"
	tagCRC                    = "63"
)

const (
	crcMarker     = "6304"
	staticPOI     = "11"
	dynamicPOI    = "12"
	staticDefault = "01" // fallback when tag 01 is absent
)

var (
	ErrEmptyTemplate = errors.New("qris static template is empty")
	ErrBadTemplate   = errors.New("qris template is malformed (truncated TLV)")
)

// GenerateDynamicQRIS converts a static merchant QRIS template into a dynamic
// QRIS carrying `amount` (in IDR cents), then appends a fresh CRC16 checksum.
func GenerateDynamicQRIS(staticTemplate string, amount int64) (string, error) {
	if len(staticTemplate) == 0 {
		return "", ErrEmptyTemplate
	}

	body := stripCRC(staticTemplate)
	tags, err := parseTLV(body)
	if err != nil {
		return "", err
	}

	amountStr := strconv.FormatInt(amount, 10)

	// Mark as dynamic (tag 01 -> "12").
	if _, ok := tags[tagPointOfInitiation]; ok {
		tags[tagPointOfInitiation] = dynamicPOI
	}

	// Set or replace the amount tag.
	tags[tagTransactionAmount] = amountStr

	order := orderedKeys(tags)
	out := ""
	inserted := false
	for _, tag := range order {
		if tag == tagCRC {
			continue
		}
		if !inserted && tag > tagTransactionAmount {
			out += tlv(tagTransactionAmount, amountStr)
			inserted = true
		}
		out += tlv(tag, tags[tag])
	}
	if !inserted {
		out += tlv(tagTransactionAmount, amountStr)
	}

	return out + crcMarker + crc16(out+crcMarker), nil
}

// stripCRC removes the trailing CRC tag ("6304" + optional 4 hex chars) from the payload.
func stripCRC(s string) string {
	idx := strings.LastIndex(s, crcMarker)
	if idx >= 0 {
		return s[:idx]
	}
	return s
}

// parseTLV decodes a tag/length/value sequence. Lengths are decimal, 2 digits.
func parseTLV(s string) (map[string]string, error) {
	tags := make(map[string]string)
	for i := 0; i < len(s); {
		if i+4 > len(s) {
			return nil, ErrBadTemplate
		}
		tag := s[i : i+2]
		length, err := strconv.Atoi(s[i+2 : i+4])
		if err != nil || length < 0 {
			return nil, ErrBadTemplate
		}
		valStart := i + 4
		valEnd := valStart + length
		if valEnd > len(s) {
			return nil, ErrBadTemplate
		}
		tags[tag] = s[valStart:valEnd]
		i = valEnd
	}
	if len(tags) == 0 {
		return nil, ErrBadTemplate
	}
	return tags, nil
}

// tlv encodes one tag/length/value record.
func tlv(tag, value string) string {
	return fmt.Sprintf("%s%02d%s", tag, len(value), value)
}

// orderedKeys returns map keys sorted ascending (as strings).
func orderedKeys(m map[string]string) []string {
	keys := make([]string, 0, len(m))
	for k := range m {
		if k == tagCRC {
			continue
		}
		keys = append(keys, k)
	}
	sortStrings(keys)
	return keys
}

func sortStrings(a []string) {
	for i := 1; i < len(a); i++ {
		for j := i; j > 0 && a[j] < a[j-1]; j-- {
			a[j], a[j-1] = a[j-1], a[j]
		}
	}
}
