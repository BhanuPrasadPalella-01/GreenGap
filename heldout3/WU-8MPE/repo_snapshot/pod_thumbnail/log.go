package main

import "log"

func logLine(level, msg string) {
	log.Printf("level=%s msg=%q", level, msg)
}
