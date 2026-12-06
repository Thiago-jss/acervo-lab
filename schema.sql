CREATE TABLE IF NOT EXISTS equipment (
    id INTEGER PRIMARY KEY,
    asset_tag TEXT NOT NULL UNIQUE CHECK (length(asset_tag) BETWEEN 1 AND 24),
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 80)
);
CREATE TABLE IF NOT EXISTS borrower (
    id INTEGER PRIMARY KEY,
    registration TEXT NOT NULL UNIQUE CHECK (length(registration) BETWEEN 1 AND 24),
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 80)
);
CREATE TABLE IF NOT EXISTS loan (
    id INTEGER PRIMARY KEY,
    equipment_id INTEGER NOT NULL REFERENCES equipment(id),
    borrower_id INTEGER NOT NULL REFERENCES borrower(id),
    checked_out_on TEXT NOT NULL,
    due_on TEXT NOT NULL CHECK (due_on >= checked_out_on),
    returned_on TEXT CHECK (returned_on >= checked_out_on)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_loan_per_equipment
    ON loan(equipment_id) WHERE returned_on IS NULL;
