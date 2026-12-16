import csv
import hashlib
import io
import re
from collections import Counter
from datetime import date, datetime

import openpyxl

from odoo import _, fields, models
from odoo.exceptions import UserError

from .account_journal import DATE_FORMATS

TAG_RE = re.compile(r"^:(\d{2}[A-Z]?):(.*)$")
BALANCE_RE = re.compile(r"^([CD])(\d{6})([A-Z]{3})(\d+,\d*)")
LINE_RE = re.compile(r"^(\d{6})(\d{4})?(RC|RD|C|D)([A-Z])?(\d+,\d*)([NFS][A-Z0-9]{3})?(.*)$")
SUFFIX_RE = re.compile(r"\s*(CR|DB|DR|K|D)$")


def _mt940_date(value):
    return date(2000 + int(value[:2]), int(value[2:4]), int(value[4:6]))


def _mt940_amount(value):
    return float(value.replace(",", "."))


def _mt940_balance(value):
    match = BALANCE_RE.match(value)
    if not match:
        raise UserError(_("Saldo MT940 tidak terbaca: %s", value))
    sign = -1 if match[1] == "D" else 1
    return match[3], sign * _mt940_amount(match[4])


def parse_mt940(text):
    """Return a list of statements: {ref, account, currency, balance_start, balance_end, lines}."""
    tags = []
    for raw in text.splitlines():
        line = raw.strip()
        match = TAG_RE.match(line)
        if match:
            tags.append([match[1], match[2]])
        elif tags and line and not line.startswith(("-", "{")):
            tags[-1][1] += "\n" + line
    statements = []
    for tag, value in tags:
        if tag == "20":
            statements.append({"ref": value.strip(), "account": "", "currency": None, "lines": []})
            statement = statements[-1]
        elif not statements:
            continue
        elif tag == "25":
            statement["account"] = value.strip()
        elif tag in ("60F", "60M"):
            statement["currency"], statement["balance_start"] = _mt940_balance(value)
        elif tag in ("62F", "62M"):
            statement["balance_end"] = _mt940_balance(value)[1]
        elif tag == "61":
            first, _sep, extra = value.partition("\n")
            match = LINE_RE.match(first)
            if not match:
                raise UserError(_("Baris :61: MT940 tidak terbaca: %s", first))
            sign = 1 if match[3] in ("C", "RD") else -1
            reference = match[7].split("//")[0].strip()
            statement["lines"].append(
                {
                    "date": _mt940_date(match[1]),
                    "amount": sign * _mt940_amount(match[5]),
                    "ref": "" if reference == "NONREF" else reference,
                    "label": extra.strip() or reference,
                    "balance": None,
                }
            )
        elif tag == "86" and statement["lines"]:
            statement["lines"][-1]["label"] = " ".join(value.split())
    return statements


def _parse_amount(value, decimal):
    if value is None or value == "":
        return None
    if isinstance(value, int | float):
        return float(value)
    text = str(value).strip().upper()
    if not text:
        return None
    sign = 1
    match = SUFFIX_RE.search(text)
    if match:
        sign = 1 if match[1] in ("CR", "K") else -1
        text = text[: match.start()]
    text = text.replace(" ", "")
    text = text.replace(".", "").replace(",", ".") if decimal == "," else text.replace(",", "")
    try:
        return sign * float(text)
    except ValueError:
        return None


def _parse_date(value, date_format):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value or "").strip(), date_format).date()
    except ValueError:
        return None


def _csv_rows(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    delimiter = max(",;\t|", key=text[:8192].count)
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


def _xlsx_rows(data):
    book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    return [list(row) for row in book.worksheets[0].iter_rows(values_only=True)]


def parse_table(rows, journal):
    """Return one statement dict from CSV/XLSX rows using the journal's column mapping."""

    def norm(value):
        return " ".join(str(value or "").split()).lower()

    heads = {
        "date": journal.athera_csv_date_col,
        "label": journal.athera_csv_label_col,
        "amount": journal.athera_csv_amount_col,
        "debit": not journal.athera_csv_amount_col and journal.athera_csv_debit_col,
        "credit": not journal.athera_csv_amount_col and journal.athera_csv_credit_col,
        "balance": journal.athera_csv_balance_col,
        "ref": journal.athera_csv_ref_col,
    }
    header_at = next((i for i, row in enumerate(rows) if norm(heads["date"]) in map(norm, row)), None)
    if header_at is None:
        raise UserError(_("Kolom '%s' tidak ditemukan. Periksa pemetaan kolom di jurnal.", heads["date"]))
    header = [norm(cell) for cell in rows[header_at]]
    cols = {}
    for key, head in heads.items():
        if not head:
            continue
        if norm(head) not in header:
            raise UserError(
                _(
                    "Kolom '%(head)s' tidak ditemukan. Kolom di file: %(found)s",
                    head=head,
                    found=", ".join(filter(None, rows[header_at])),
                )
            )
        cols[key] = header.index(norm(head))

    def cell(row, key):
        index = cols.get(key)
        return row[index] if index is not None and index < len(row) else None

    decimal = journal.athera_csv_decimal
    lines = []
    for number, row in enumerate(rows[header_at + 1 :], start=header_at + 2):
        if "amount" in cols:
            amount = _parse_amount(cell(row, "amount"), decimal)
        else:
            debit = _parse_amount(cell(row, "debit"), decimal)
            credit = _parse_amount(cell(row, "credit"), decimal)
            amount = None if debit is None and credit is None else (credit or 0.0) - (debit or 0.0)
        line_date = _parse_date(cell(row, "date"), DATE_FORMATS[journal.athera_csv_date_format][1])
        if line_date is None:
            if amount is None:
                continue  # blank or footer row
            raise UserError(_("Baris %(row)s: tanggal '%(value)s' tidak terbaca.", row=number, value=cell(row, "date")))
        if amount is None:
            raise UserError(_("Baris %s: jumlah kosong atau tidak terbaca.", number))
        lines.append(
            {
                "date": line_date,
                "amount": amount,
                "label": " ".join(str(cell(row, "label") or "").split()) or "/",
                "ref": str(cell(row, "ref") or "").strip(),
                "balance": _parse_amount(cell(row, "balance"), decimal),
            }
        )
    if lines and lines[0]["date"] > lines[-1]["date"]:
        lines.reverse()  # newest first in the file
    statement = {"ref": "", "lines": lines}
    if lines and lines[0]["balance"] is not None and lines[-1]["balance"] is not None:
        statement["balance_start"] = lines[0]["balance"] - lines[0]["amount"]
        statement["balance_end"] = lines[-1]["balance"]
    return [statement]


class AtheraBankStatementImport(models.Model):
    _name = "athera.bank.statement.import"
    _description = "Athera import mutasi bank"
    _order = "id desc"

    journal_id = fields.Many2one("account.journal", string="Jurnal", required=True, readonly=True, index=True)
    company_id = fields.Many2one(related="journal_id.company_id", store=True)
    name = fields.Char(string="File", required=True, readonly=True)
    sha256 = fields.Char(required=True, readonly=True)
    statement_ids = fields.Many2many("account.bank.statement", string="Rekening koran", readonly=True)
    line_count = fields.Integer(string="Baris dibuat", readonly=True)
    skipped_count = fields.Integer(string="Baris dilewati (sudah ada)", readonly=True)

    _journal_sha256_uniq = models.Constraint(
        "UNIQUE(journal_id, sha256)",
        "File ini sudah pernah diimpor ke jurnal ini.",
    )

    def _parse(self, journal, data):
        if re.search(rb"(^|\n)\s*:20:", data):
            statements = parse_mt940(data.decode("utf-8", errors="replace"))
            self._check_mt940(journal, statements)
            return statements
        rows = _xlsx_rows(data) if data[:2] == b"PK" else _csv_rows(data)
        return parse_table(rows, journal)

    def _check_mt940(self, journal, statements):
        currency = (journal.currency_id or journal.company_id.currency_id).name
        own = re.sub(r"\D", "", journal.bank_account_id.account_number or "")
        for statement in statements:
            if statement["currency"] and statement["currency"] != currency:
                raise UserError(
                    _(
                        "Mata uang rekening koran %(got)s berbeda dengan jurnal (%(want)s).",
                        got=statement["currency"],
                        want=currency,
                    )
                )
            if own and own not in re.sub(r"\D", "", statement["account"]):
                raise UserError(
                    _(
                        "Rekening di file (%(got)s) bukan rekening jurnal ini (%(want)s).",
                        got=statement["account"],
                        want=journal.bank_account_id.account_number,
                    )
                )

    def _import_file(self, journal, data, filename):
        """Import one statement file into a bank journal; return the created statement lines."""
        journal.ensure_one()
        if journal.type != "bank":
            raise UserError(_("Pilih jurnal bertipe Bank."))
        sha256 = hashlib.sha256(data).hexdigest()
        earlier = self.search([("journal_id", "=", journal.id), ("sha256", "=", sha256)], limit=1)
        if earlier:
            raise UserError(
                _(
                    "File ini sudah pernah diimpor ke jurnal %(journal)s pada %(date)s (%(name)s).",
                    journal=journal.name,
                    date=fields.Datetime.to_string(earlier.create_date),
                    name=earlier.name,
                )
            )
        statements = self._parse(journal, data)
        for statement in statements:
            seen = Counter()
            for line in statement["lines"]:
                base = f"{journal.id}|{line['date']}|{line['amount']:.2f}|{line['label']}|{line['balance']}"
                seen[base] += 1
                line["key"] = hashlib.sha256(f"{base}|{seen[base]}".encode()).hexdigest()
        keys = [line["key"] for statement in statements for line in statement["lines"]]
        if not keys:
            raise UserError(_("Tidak ada baris transaksi di file ini."))
        Line = self.env["account.bank.statement.line"]
        existing = set(
            Line.search([("journal_id", "=", journal.id), ("athera_import_key", "in", keys)]).mapped(
                "athera_import_key"
            )
        )
        if existing.issuperset(keys):
            raise UserError(_("Semua baris di file ini sudah pernah diimpor ke jurnal %s.", journal.name))
        created = self.env["account.bank.statement"]
        for statement in statements:
            new = [line for line in statement["lines"] if line["key"] not in existing]
            if not new:
                continue
            vals = {
                "name": " ".join(filter(None, [filename, statement["ref"]])),
                "journal_id": journal.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "journal_id": journal.id,
                            "date": line["date"],
                            "payment_ref": line["label"],
                            "ref": line["ref"] or False,
                            "amount": line["amount"],
                            "athera_import_key": line["key"],
                        },
                    )
                    for line in new
                ],
            }
            if "balance_end" in statement:
                vals["balance_end_real"] = statement["balance_end"]
                if len(new) == len(statement["lines"]) and "balance_start" in statement:
                    vals["balance_start"] = statement["balance_start"]
                else:  # earlier lines already imported: start where the new lines start
                    vals["balance_start"] = statement["balance_end"] - sum(line["amount"] for line in new)
            created |= created.create(vals)
        self.create(
            {
                "journal_id": journal.id,
                "name": filename or "/",
                "sha256": sha256,
                "statement_ids": [(6, 0, created.ids)],
                "line_count": len(created.line_ids),
                "skipped_count": len(keys) - len(created.line_ids),
            }
        )
        return created.line_ids
