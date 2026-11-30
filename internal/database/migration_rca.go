package database

import (
	"database/sql"
	"errors"
	"net/url"
	"strings"

	"github.com/Tencent/WeKnora/migrations/rca"
	"github.com/golang-migrate/migrate/v4"
	sqlite3migrate "github.com/golang-migrate/migrate/v4/database/sqlite3"
	"github.com/golang-migrate/migrate/v4/source/iofs"
)

const rcaMigrationsTable = "rca_schema_migrations"

func runRCAMigrations(dsn string, opts MigrationOptions) error {
	dialect := "postgres"
	if strings.HasPrefix(dsn, "sqlite3://") {
		dialect = "sqlite"
	}
	source, err := iofs.New(rca.Files, dialect)
	if err != nil {
		return err
	}
	defer source.Close()

	var m *migrate.Migrate
	if opts.SQLiteDBPath != "" {
		db, err := sql.Open("sqlite3", opts.SQLiteDBPath)
		if err != nil {
			return err
		}
		driver, err := sqlite3migrate.WithInstance(db, &sqlite3migrate.Config{MigrationsTable: rcaMigrationsTable})
		if err != nil {
			db.Close()
			return err
		}
		m, err = migrate.NewWithInstance("iofs", source, "sqlite3", driver)
		if err != nil {
			driver.Close()
			return err
		}
	} else {
		migrationURL, err := url.Parse(dsn)
		if err != nil {
			return err
		}
		query := migrationURL.Query()
		query.Set("x-migrations-table", rcaMigrationsTable)
		query.Del("x-migrations-table-quoted")
		migrationURL.RawQuery = query.Encode()
		m, err = migrate.NewWithSourceInstance("iofs", source, migrationURL.String())
		if err != nil {
			return err
		}
	}
	defer m.Close()

	if err := m.Up(); err != nil && !errors.Is(err, migrate.ErrNoChange) {
		return err
	}
	return nil
}
