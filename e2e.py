from contextlib import contextmanager
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from app import create_app


OUT = Path(__file__).resolve().parent / 'evidencias'


@contextmanager
def running_app():
    with TemporaryDirectory(prefix='acervo-e2e-') as directory:
        path = Path(directory) / 'test.sqlite3'
        app = create_app(path)
        result = app.test_cli_runner().invoke(args=['init-db', '--demo'])
        if result.exit_code != 0:
            raise RuntimeError(result.output) from result.exception
        server = make_server('127.0.0.1', 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}', path
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


def insert_item(page, code, name):
    page.get_by_label('Patrimônio').fill(code)
    page.get_by_label('Nome', exact=True).fill(name)
    page.get_by_role('button', name='Cadastrar').click()


def fill_checkout(page):
    page.get_by_label('Equipamento', exact=True).select_option(label='EQ-101 · Câmera DSLR')
    page.get_by_label('Solicitante', exact=True).select_option(label='Ana Exemplo · MAT-001')
    page.get_by_label('Devolução prevista').fill((date.today() + timedelta(days=1)).isoformat())


def submit_checkout(page):
    page.get_by_role('button', name='Confirmar retirada').click()


def snap(page, key):
    page.screenshot(path=OUT / f'{key}.png', full_page=True, animations='disabled')


def run_case(case, page, context, url, db):
    if case in ('CT01', 'CT02'):
        page.goto(url + '/equipamentos')
        if case == 'CT01':
            snap(page, 'tela-1-equipamentos')
            insert_item(page, 'EQ-103', 'Gravador digital')
            expect(page.get_by_role('status')).to_have_text('Equipamento cadastrado com sucesso.')
            snap(page, case)
            page.reload()
            expect(page.get_by_role('row').filter(has_text='EQ-103')).to_contain_text('Gravador digital')
            assert db.execute('SELECT name FROM equipment WHERE asset_tag=?', ('EQ-103',)).fetchall() == [('Gravador digital',)]
            return 'Confirmação exibida; EQ-103 permaneceu após recarga e foi confirmado no SQLite.'
        insert_item(page, 'EQ-101', 'Outra câmera')
        expect(page.get_by_role('alert')).to_have_text('Já existe um equipamento com esse patrimônio.')
        assert db.execute('SELECT asset_tag, name FROM equipment ORDER BY asset_tag').fetchall() == [('EQ-101', 'Câmera DSLR'), ('EQ-102', 'Tripé de alumínio')]
        snap(page, case)
        return 'Duplicidade avisada; inventário manteve os dois registros originais.'

    page.goto(url + '/retiradas/nova')
    fill_checkout(page)
    if case == 'CT03':
        snap(page, 'tela-3-retirada')
    if case == 'CT04':
        stale_page = context.new_page()
        stale_page.goto(url + '/retiradas/nova')
        fill_checkout(stale_page)
    submit_checkout(page)
    expect(page.get_by_role('status')).to_have_text('Retirada registrada com sucesso.')
    expect(page.get_by_role('row').filter(has_text='EQ-101')).to_contain_text('Em aberto')
    saved = db.execute('SELECT equipment_id, borrower_id, due_on, returned_on FROM loan').fetchall()
    assert saved == [(1, 1, (date.today() + timedelta(days=1)).isoformat(), None)]
    if case == 'CT03':
        snap(page, case)
        page.reload()
        snap(page, 'tela-4-movimentacoes')
        return 'Retirada confirmada e listada como Em aberto; prazo e devolução nula conferidos no banco.'
    if case == 'CT04':
        submit_checkout(stale_page)
        expect(stale_page.get_by_role('alert')).to_have_text('O equipamento já possui uma retirada em aberto.')
        assert db.execute('SELECT COUNT(*) FROM loan WHERE returned_on IS NULL').fetchone() == (1,)
        snap(stale_page, case)
        return 'Segunda tentativa rejeitada; apenas um empréstimo em aberto no banco.'
    page.get_by_role('button', name='Registrar devolução').click()
    expect(page.get_by_role('status')).to_have_text('Devolução registrada com sucesso.')
    expect(page.get_by_role('row').filter(has_text='EQ-101')).to_contain_text('Devolvido')
    assert db.execute('SELECT returned_on FROM loan').fetchall() == [(date.today().isoformat(),)]
    snap(page, case)
    page.get_by_role('link', name='Equipamentos').click()
    expect(page.get_by_role('row').filter(has_text='EQ-101')).to_contain_text('Disponível')
    snap(page, 'CT05-acervo')
    return 'Histórico atualizado para Devolvido; data gravada e EQ-101 disponível no acervo.'


def main():
    OUT.mkdir(exist_ok=True)
    results = {}
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        for case in ('CT01', 'CT02', 'CT03', 'CT04', 'CT05'):
            with running_app() as (url, path), sqlite3.connect(path) as db:
                context = browser.new_context(viewport={'width': 1080, 'height': 625}, device_scale_factor=1.5, locale='pt-BR')
                results[case] = run_case(case, context.new_page(), context, url, db)
                context.close()
                print(f'{case}: {results[case]}', flush=True)
        with running_app() as (url, _path):
            page = browser.new_page(viewport={'width': 1080, 'height': 625}, device_scale_factor=1.5)
            page.goto(url + '/solicitantes')
            expect(page.get_by_role('heading', name='Solicitantes')).to_be_visible()
            snap(page, 'tela-2-solicitantes')
            page.goto(url + '/retiradas/nova')
            fill_checkout(page)
            submit_checkout(page)
            expect(page.get_by_role('status')).to_have_text('Retirada registrada com sucesso.')
            page.set_viewport_size({'width': 390, 'height': 844})
            for route in ('/equipamentos', '/solicitantes', '/retiradas/nova', '/movimentacoes'):
                page.goto(url + route)
                assert page.locator('body').evaluate('(body) => body.scrollWidth <= window.innerWidth'), route
            print('RNF01: quatro telas verificadas a 390 px sem rolagem horizontal da página.')
        browser.close()
    (OUT / 'resultados.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
