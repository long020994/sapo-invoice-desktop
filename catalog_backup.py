"""Full Sapo snapshots, downloaded only on request or at Windows sign-in."""
import json
import os
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import sapo_direct
from config_store import ConfigStore


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def backup_catalog(config, destination, data_dir):
    destination, data_dir = Path(destination), Path(data_dir)
    before = destination.stat().st_mtime_ns if destination.exists() else None
    products = sapo_direct.download_products(sapo_direct.SapoApiClient(config))
    if not products:
        raise ValueError('Sapo trả về danh mục rỗng; giữ nguyên dữ liệu trên máy.')
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    snapshot = data_dir / 'backups' / ('products-' + stamp + '.json')
    atomic_json(snapshot, products)
    old = json.loads(destination.read_text(encoding='utf-8')) if destination.exists() else []
    database = sapo_direct.build_database(products, old)
    if not database:
        raise ValueError('Không đọc được phiên bản sản phẩm; giữ nguyên dữ liệu trên máy.')
    # Do not replace edits made while a background download was running.
    unchanged = (destination.stat().st_mtime_ns if destination.exists() else None) == before
    if unchanged:
        if destination.exists():
            atomic_json(data_dir / 'backups' / ('local-' + stamp + '.json'), old)
        atomic_json(destination, database)
    status = {'updated_at': datetime.now().isoformat(timespec='seconds'),
              'count': len(database), 'snapshot': str(snapshot), 'applied': unchanged}
    atomic_json(data_dir / 'catalog_sync_status.json', status)
    return status


def run_startup_backup():
    data_dir = Path(os.environ['LOCALAPPDATA']) / 'SapoInvoiceDesktop'
    config = ConfigStore(data_dir / 'settings.json').load()
    destination = config.get('database_path') or data_dir / 'sapo_database.json'
    try:
        credentials = sapo_direct.validate_config({
            'store': config.get('sapo_store'), 'auth_mode': config.get('sapo_auth_mode', 'basic'),
            'api_key': config.get('sapo_api_key'), 'api_secret': config.get('sapo_api_secret'),
            'access_token': config.get('sapo_access_token')})
    except ValueError:
        credentials = sapo_direct.load_saved_config()
    for attempt in range(3):
        try:
            return backup_catalog(credentials, destination, data_dir)
        except Exception as exc:
            atomic_json(data_dir / 'catalog_sync_error.json', {
                'at': datetime.now().isoformat(), 'error': str(exc)})
            if attempt == 2:
                return None
            time.sleep(30)
