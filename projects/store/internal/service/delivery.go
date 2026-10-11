package service

import (
	"bytes"
	"context"
	"fmt"
	"log/slog"
	"strings"
	"text/template"

	"store.hanzserver.online/internal/adapter/email"
	"store.hanzserver.online/internal/config"
	"store.hanzserver.online/internal/store"
)

// DeliveryService sends the customer their download links once an order is paid.
type DeliveryService struct {
	orders  *store.OrderRepo
	mailer  email.Mailer
	cfg     config.Config
	tmpl    *template.Template
}

func NewDeliveryService(orders *store.OrderRepo, mailer email.Mailer, cfg config.Config) *DeliveryService {
	d := &DeliveryService{orders: orders, mailer: mailer, cfg: cfg}
	d.tmpl = template.Must(template.New("email").Parse(emailBody))
	return d
}

// Deliver sends the purchase email and records the fulfilment timestamp.
func (s *DeliveryService) Deliver(ctx context.Context, code string) error {
	o, err := s.orders.GetWithItems(ctx, code)
	if err != nil {
		return err
	}
	if len(o.Items) == 0 {
		return fmt.Errorf("order %s tidak punya item", code)
	}

	var links []downloadLink
	for _, it := range o.Items {
		links = append(links, downloadLink{
			Title: it.TitleSnapshot,
			URL:   s.cfg.App.PublicURL + "/d/" + it.DownloadToken,
			Limit: it.MaxDownloads,
		})
	}

	var body bytes.Buffer
	if err := s.tmpl.Execute(&body, map[string]any{
		"Name":   o.CustomerName,
		"Code":   o.Code,
		"Total":  o.FormattedTotal(),
		"Links":  links,
		"Store":  s.cfg.App.Name,
	}); err != nil {
		return fmt.Errorf("render email: %w", err)
	}

	msg := email.Message{
		To:      o.CustomerEmail,
		Subject: fmt.Sprintf("[%s] Pembayaran terkonfirmasi — %s", s.cfg.App.Name, o.Code),
		Body:    body.String(),
	}
	if err := s.mailer.Send(ctx, msg); err != nil {
		slog.Error("send delivery email failed", "order", code, "err", err)
		return err
	}
	slog.Info("delivery email sent", "order", code, "to", o.CustomerEmail)
	return nil
}

type downloadLink struct {
	Title string
	URL   string
	Limit int
}

const emailBody = `Halo {{.Name}},

Pembayaran untuk pesanan {{.Code}} telah kami terima. Terima kasih!

Total: {{.Total}}

Tautan unduhan Anda (berlaku sesuai batas unduhan per item):

{{range .Links}}- {{.Title}}
  {{.URL}}
  Maksimal unduhan: {{.Limit}}

{{end}}
Simpan email ini. Jika tautan kedaluwarsa, balas email ini dan tim {{.Store}} akan membantu Anda.

— {{.Store}}`

// SplitLines is a small helper kept for template/formatting consistency.
func SplitLines(s string) []string {
	out := strings.Split(s, "\n")
	clean := out[:0]
	for _, l := range out {
		if strings.TrimSpace(l) != "" {
			clean = append(clean, l)
		}
	}
	return clean
}
