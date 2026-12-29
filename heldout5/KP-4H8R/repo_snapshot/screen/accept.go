package screen

import "regexp"

// accepted is the label code that may enter billing.
var accepted = regexp.MustCompile(`^[A-Z]{2}\d{9}[A-Z]{2}$`)

func Accept(code string) bool {
	return accepted.MatchString(code)
}
