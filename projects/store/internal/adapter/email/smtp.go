// Package email sends transactional messages (order confirmation, download
// links). In dev it logs to stdout instead of touching a real SMTP server.
package email

import (
	"context"
	"fmt"
	"log/slog"
	"net/smtp"
	"strings"
)

type Mailer interface {
	Send(ctx context.Context, msg Message) error
}

type Message struct {
	To      string
	Subject string
	Body    string // plain text
	IsHTML  bool
}

// LogMailer writes the message to the structured logger. Used in development
// and tests so the flow can be verified without an SMTP relay.
type LogMailer struct{}

func NewLogMailer() *LogMailer { return &LogMailer{} }

func (m *LogMailer) Send(ctx context.Context, msg Message) error {
	slog.Info("email (dev mode — not sent)",
		"to", msg.To,
		"subject", msg.Subject,
		"body_len", len(msg.Body))
	fmt.Printf("--- EMAIL to %s ---\nSubject: %s\n%s\n--- END ---\n",
		msg.To, msg.Subject, msg.Body)
	return nil
}

// SMTPMailer talks to a real SMTP server with plain AUTH.
type SMTPMailer struct {
	Host, Port, User, Pass, From string
}

func NewSMTPMailer(host, port, user, pass, from string) *SMTPMailer {
	return &SMTPMailer{Host: host, Port: port, User: user, Pass: pass, From: from}
}

func (m *SMTPMailer) Send(ctx context.Context, msg Message) error {
	if m.Host == "" {
		return fmt.Errorf("smtp not configured")
	}

	from := m.From
	if from == "" {
		from = m.User
	}

	contentType := "text/plain; charset=UTF-8"
	if msg.IsHTML {
		contentType = "text/html; charset=UTF-8"
	}

	headers := []string{
		"From: " + from,
		"To: " + msg.To,
		"Subject: " + mimeEncode(msg.Subject),
		"MIME-Version: 1.0",
		"Content-Type: " + contentType,
	}
	raw := strings.Join(headers, "\r\n") + "\r\n\r\n" + msg.Body

	addr := m.Host + ":" + m.Port
	var auth smtp.Auth
	if m.User != "" {
		auth = smtp.PlainAuth("", m.User, m.Pass, m.Host)
	}
	return smtp.SendMail(addr, auth, parseAddress(from), []string{msg.To}, []byte(raw))
}

// mimeEncode encodes a header value as quoted-printable UTF-8 when it holds
// non-ASCII characters, so Indonesian subject lines survive the wire.
func mimeEncode(s string) string {
	if isASCII(s) {
		return s
	}
	var b strings.Builder
	for _, r := range s {
		if r > 127 {
			fmt.Fprintf(&b, "=?UTF-8?B?")
			// Minimal QP-ish encoding for correctness without importing mime/quotedprintable
			for _, by := range []byte(string(r)) {
				fmt.Fprintf(&b, "=%02X", by)
			}
			fmt.Fprintf(&b, "?=")
		} else {
			b.WriteRune(r)
		}
	}
	return b.String()
}

func isASCII(s string) bool {
	for _, r := range s {
		if r > 127 {
			return false
		}
	}
	return true
}

func parseAddress(from string) string {
	if i := strings.Index(from, "<"); i >= 0 {
		if j := strings.Index(from, ">"); j > i {
			return from[i+1 : j]
		}
	}
	return from
}
