from contextlib import closing
from datetime import date
import os
from pathlib import Path
from secrets import compare_digest, token_urlsafe
import sqlite3

import click
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

from acervo import Borrower, Equipment, Loan, LoanStore, RuleViolation, initialize, inventory, open_db


def create_app(database=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE=Path(database or os.environ.get('ACERVO_DB') or Path(app.instance_path) / 'acervo.sqlite3'),
        SECRET_KEY=os.environ.get('ACERVO_SECRET_KEY') or token_urlsafe(32),
        SESSION_COOKIE_SAMESITE='Strict', MAX_CONTENT_LENGTH=8192,
        TRUSTED_HOSTS=['localhost', '127.0.0.1'],
    )

    def db():
        if 'db' not in g:
            g.db = open_db(app.config['DATABASE'])
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        connection = g.pop('db', None)
        if connection is not None:
            connection.close()

    @app.before_request
    def check_form_token():
        if request.method == 'POST':
            expected = session.get('form_token', '')
            if not expected or not compare_digest(expected.encode(), request.form.get('token', '').encode()):
                abort(400, 'Formulário expirado. Recarregue a página e tente novamente.')

    @app.context_processor
    def common():
        if 'form_token' not in session:
            session['form_token'] = token_urlsafe(24)
        return {'form_token': session['form_token'], 'today': date.today().isoformat()}

    @app.template_filter('brdate')
    def brdate(value):
        return date.fromisoformat(value).strftime('%d/%m/%Y') if value else '—'

    @app.cli.command('init-db')
    @click.option('--demo', is_flag=True, help='Inclui cadastros fictícios.')
    def init_db(demo):
        path = app.config['DATABASE']
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(open_db(path)) as connection:
            initialize(connection)
            if demo:
                with connection:
                    connection.executemany('INSERT INTO equipment (asset_tag, name) VALUES (?, ?) ON CONFLICT(asset_tag) DO NOTHING', [('EQ-101', 'Câmera DSLR'), ('EQ-102', 'Tripé de alumínio')])
                    connection.executemany('INSERT INTO borrower (registration, name) VALUES (?, ?) ON CONFLICT(registration) DO NOTHING', [('MAT-001', 'Ana Exemplo'), ('MAT-002', 'Bruno Exemplo')])
        click.echo(f'Banco inicializado: {path}')

    @app.get('/')
    def home():
        return redirect(url_for('equipment'))

    @app.route('/equipamentos', methods=['GET', 'POST'])
    def equipment():
        error, status = '', 200
        if request.method == 'POST':
            try:
                item = Equipment.register(request.form.get('asset_tag', ''), request.form.get('name', ''))
                with db() as connection:
                    inserted = connection.execute(
                        '''INSERT INTO equipment (asset_tag, name) VALUES (?, ?)
                           ON CONFLICT(asset_tag) DO NOTHING''', (item.asset_tag, item.name),
                    )
                if not inserted.rowcount:
                    error, status = 'Já existe um equipamento com esse patrimônio.', 409
                else:
                    flash('Equipamento cadastrado com sucesso.')
                    return redirect(url_for('equipment'), code=303)
            except RuleViolation as exc:
                error, status = str(exc), 422
        return render_template('catalog.html', rows=inventory(db()), kind='equipment', error=error), status

    @app.route('/solicitantes', methods=['GET', 'POST'])
    def borrowers():
        error, status = '', 200
        if request.method == 'POST':
            try:
                person = Borrower.register(request.form.get('registration', ''), request.form.get('name', ''))
                with db() as connection:
                    inserted = connection.execute(
                        '''INSERT INTO borrower (registration, name) VALUES (?, ?)
                           ON CONFLICT(registration) DO NOTHING''', (person.registration, person.name),
                    )
                if not inserted.rowcount:
                    error, status = 'Já existe um solicitante com essa matrícula.', 409
                else:
                    flash('Solicitante cadastrado com sucesso.')
                    return redirect(url_for('borrowers'), code=303)
            except RuleViolation as exc:
                error, status = str(exc), 422
        people = db().execute('SELECT * FROM borrower ORDER BY registration').fetchall()
        return render_template('catalog.html', rows=people, kind='borrowers', error=error), status

    @app.route('/retiradas/nova', methods=['GET', 'POST'])
    def checkout():
        error, status = '', 200
        if request.method == 'POST':
            try:
                loan = Loan.checkout(request.form.get('equipment_id', ''), request.form.get('borrower_id', ''),
                                     request.form.get('due_on', ''), date.today())
            except RuleViolation as exc:
                error, status = str(exc), 422
            else:
                try:
                    LoanStore(db()).register_checkout(loan)
                except RuleViolation as exc:
                    error, status = str(exc), 409
                else:
                    flash('Retirada registrada com sucesso.')
                    return redirect(url_for('history'), code=303)
        available = [item for item in inventory(db()) if item['available']]
        people = db().execute('SELECT * FROM borrower ORDER BY name').fetchall()
        return render_template('checkout.html', items=available, people=people, error=error), status

    @app.get('/movimentacoes')
    def history():
        return render_template('history.html', rows=LoanStore(db()).history(), error='')

    @app.post('/movimentacoes/<int:loan_id>/devolucao')
    def return_loan(loan_id):
        if not 0 < loan_id < 2**63:
            abort(404)
        store = LoanStore(db())
        try:
            store.register_return(loan_id, date.today())
        except RuleViolation as exc:
            return render_template('history.html', rows=store.history(), error=str(exc)), 409
        flash('Devolução registrada com sucesso.')
        return redirect(url_for('history'), code=303)

    return app
