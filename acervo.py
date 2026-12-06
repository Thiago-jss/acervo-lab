from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
import sqlite3


class RuleViolation(ValueError):
    pass


def clean_identity(code: str, name: str) -> tuple[str, str]:
    code, name = code.strip().upper(), name.strip()
    if not re.fullmatch(r'[A-Z0-9-]{1,24}', code):
        raise RuleViolation('Use de 1 a 24 letras, números ou hífens no identificador.')
    if not 1 <= len(name) <= 80:
        raise RuleViolation('Informe um nome com até 80 caracteres.')
    return code, name


@dataclass(frozen=True)
class Equipment:
    asset_tag: str
    name: str

    @classmethod
    def register(cls, asset_tag: str, name: str):
        return cls(*clean_identity(asset_tag, name))


@dataclass(frozen=True)
class Borrower:
    registration: str
    name: str

    @classmethod
    def register(cls, registration: str, name: str):
        return cls(*clean_identity(registration, name))


@dataclass(frozen=True)
class Loan:
    equipment_id: int
    borrower_id: int
    checked_out_on: date
    due_on: date

    @classmethod
    def checkout(cls, equipment_id: str, borrower_id: str, due_on: str, today: date):
        try:
            if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', due_on):
                raise ValueError
            deadline = date.fromisoformat(due_on)
            equipment, borrower = int(equipment_id), int(borrower_id)
            if not (0 < equipment < 2**63 and 0 < borrower < 2**63):
                raise ValueError
        except ValueError:
            raise RuleViolation('Selecione o equipamento, o solicitante e um prazo válido.') from None
        if deadline < today:
            raise RuleViolation('O prazo não pode ser anterior à retirada.')
        return cls(equipment, borrower, today, deadline)


class LoanStore:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def register_checkout(self, loan: Loan) -> None:
        try:
            with self.connection:
                self.connection.execute(
                    '''INSERT INTO loan (equipment_id, borrower_id, checked_out_on, due_on)
                       VALUES (?, ?, ?, ?)''',
                    (loan.equipment_id, loan.borrower_id,
                     loan.checked_out_on.isoformat(), loan.due_on.isoformat()),
                )
        except sqlite3.IntegrityError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                raise RuleViolation('O equipamento já possui uma retirada em aberto.') from None
            if exc.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
                raise RuleViolation('Equipamento ou solicitante não encontrado.') from None
            raise

    def register_return(self, loan_id: int, today: date) -> None:
        with self.connection:
            result = self.connection.execute(
                '''UPDATE loan SET returned_on = ?
                   WHERE id = ? AND returned_on IS NULL AND checked_out_on <= ?''',
                (today.isoformat(), loan_id, today.isoformat()),
            )
            if result.rowcount != 1:
                raise RuleViolation('Não há uma retirada em aberto para devolver nesta data.')

    def history(self):
        return self.connection.execute(
            '''SELECT l.*, e.asset_tag, e.name AS equipment_name, b.name AS borrower_name
               FROM loan l JOIN equipment e ON e.id = l.equipment_id
               JOIN borrower b ON b.id = l.borrower_id ORDER BY l.id DESC'''
        ).fetchall()


def open_db(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


def initialize(connection: sqlite3.Connection) -> None:
    connection.executescript(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))


def inventory(connection: sqlite3.Connection):
    return connection.execute(
        '''SELECT e.*, NOT EXISTS (SELECT 1 FROM loan l WHERE l.equipment_id = e.id
                  AND l.returned_on IS NULL) AS available
           FROM equipment e ORDER BY e.asset_tag'''
    ).fetchall()
