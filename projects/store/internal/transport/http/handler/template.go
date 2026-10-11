package handler

import (
	"errors"
	"fmt"
	"html/template"
	"io"
	"io/fs"
	"os"
	"strings"
	"time"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/domain"
)

// TemplateRegistry parses and caches all HTML templates at startup.
type TemplateRegistry struct {
	templates map[string]*template.Template
}

// NewTemplateRegistry walks the given FS (usually embedded) and compiles templates.
// It assumes layouts are in "layout/" and pages in "pages/" or "admin/".
func NewTemplateRegistry(fsys fs.FS) (*TemplateRegistry, error) {
	templates := make(map[string]*template.Template)

	// Gather all layout templates (base, admin, etc.)
	var layouts []string
	err := fs.WalkDir(fsys, "layout", func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if !d.IsDir() && strings.HasSuffix(path, ".html") {
			layouts = append(layouts, path)
		}
		return nil
	})
	if err != nil && !os.IsNotExist(err) {
		return nil, err
	}

	funcMap := template.FuncMap{
		"dict": func(values ...interface{}) (map[string]interface{}, error) {
			if len(values)%2 != 0 {
				return nil, errors.New("invalid dict call")
			}
			dict := make(map[string]interface{}, len(values)/2)
			for i := 0; i < len(values); i += 2 {
				key, ok := values[i].(string)
				if !ok {
					return nil, errors.New("dict keys must be strings")
				}
				dict[key] = values[i+1]
			}
			return dict, nil
		},
		"formatRupiah": domain.FormatRupiah,
		"add": func(a, b int) int { return a + b },
		"sub": func(a, b int) int { return a - b },
		"mul": func(a, b int) int { return a * b },
		"div": func(a, b int) int {
			if b == 0 {
				return 0
			}
			return a / b
		},
		"seq": func(start, end int) []int {
			if end < start {
				return nil
			}
			out := make([]int, 0, end-start+1)
			for i := start; i <= end; i++ {
				out = append(out, i)
			}
			return out
		},
		"truncate": func(s string, max int) string {
			if len(s) <= max {
				return s
			}
			return s[:max] + "..."
		},
		"hasPrefix": strings.HasPrefix,
		"hasSuffix": strings.HasSuffix,
		"now":       time.Now,
	}

	// Helper to build a template from a page + all layouts
	parsePage := func(path string) error {
		name := strings.TrimSuffix(path, ".html")
		name = strings.ReplaceAll(name, "\\", "/")

		t := template.New(name).Funcs(funcMap)

		// Parse the page itself
		b, err := fs.ReadFile(fsys, path)
		if err != nil {
			return err
		}
		t, err = t.Parse(string(b))
		if err != nil {
			return fmt.Errorf("error parsing page %s: %w", path, err)
		}

		// Parse all layouts into this template
		for _, layout := range layouts {
			lb, err := fs.ReadFile(fsys, layout)
			if err != nil {
				return err
			}
			t, err = t.Parse(string(lb))
			if err != nil {
				return fmt.Errorf("error parsing layout %s into %s: %w", layout, path, err)
			}
		}

		templates[name] = t
		return nil
	}

	// Parse storefront pages
	_ = fs.WalkDir(fsys, "pages", func(path string, d fs.DirEntry, err error) error {
		if err == nil && !d.IsDir() && strings.HasSuffix(path, ".html") {
			if err := parsePage(path); err != nil {
				return err
			}
		}
		return nil
	})

	// Parse admin pages
	_ = fs.WalkDir(fsys, "admin", func(path string, d fs.DirEntry, err error) error {
		if err == nil && !d.IsDir() && strings.HasSuffix(path, ".html") {
			if err := parsePage(path); err != nil {
				return err
			}
		}
		return nil
	})

	return &TemplateRegistry{templates: templates}, nil
}

// Render implements echo.Renderer
func (t *TemplateRegistry) Render(w io.Writer, name string, data interface{}, c echo.Context) error {
	tmpl, ok := t.templates[name]
	if !ok {
		return fmt.Errorf("template not found: %s", name)
	}

	viewData := map[string]interface{}{
		"Context":   c,
		"Data":      data,
		"CartCount": c.Get("cart_count"),
		"Admin":     c.Get("admin"),
	}

	layoutName := "base"
	if strings.HasPrefix(name, "admin/") {
		if name == "admin/login" {
			layoutName = "base"
		} else {
			layoutName = "admin"
		}
	}

	return tmpl.ExecuteTemplate(w, layoutName, viewData)
}
