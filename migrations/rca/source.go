// Package rca contains the private fork's migrations, packaged with the server.
package rca

import "embed"

// Files holds the PostgreSQL and SQLite RCA migrations.
//
//go:embed postgres/*.sql sqlite/*.sql
var Files embed.FS
