"""Upgrade real apenas no runner Ubuntu descartável; nunca executa coleta."""
import json,os,subprocess,tempfile
from pathlib import Path
from atlas_worker import __version__
from atlas_worker.config_store import config_path
from atlas_worker.config import default_state_dir
if os.environ.get('CI')!='true' or os.environ.get('RUNNER_OS')!='Linux':
    raise SystemExit('Requer runner CI Linux descartável.')
config=config_path()
assert not config.exists(),'Runner deve estar sem configuração anterior'
sentinelas={config:b'TESTE=preservado\n',config.parent/'desktop.json':b'{"background":true}',
    default_state_dir()/'tarefas'/'999.json':b'{"tarefa":{"id":999},"lotes_ok":["d0-1"]}',
    default_state_dir()/'pre-importacao'/'teste.json':b'{"publico":"preservar"}',
    default_state_dir()/'logs'/'worker.log':b'log de teste preservado\n'}
for path,data in sentinelas.items():
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
anteriores=sorted(Path(os.environ['ATLAS_PREVIOUS_PACKAGES']).rglob('*.deb'))
assert len(anteriores)==7, 'Exigir as sete versões Ubuntu com pacote'
novo=next(Path(os.environ['ATLAS_PACKAGES']).glob('*.deb'))
with tempfile.TemporaryDirectory(prefix='atlas-upgrade-') as tmp:
    for pacote in [p for anterior in anteriores for p in (anterior,novo)]:
        subprocess.run(['sudo','apt-get','install','--no-remove','--allow-downgrades','-y',str(pacote)],check=True,timeout=300)
        assert all(path.read_bytes()==data for path,data in sentinelas.items())
    result=Path(tmp)/'diagnostico.json'
    subprocess.run(['/opt/atlas-coletor/atlas-coletor','--diagnostico-instalacao',str(result)],check=True,timeout=60)
    assert json.loads(result.read_text())==dict(version=__version__,datajud_default=True,engine_stopped=True,gui=True)
    assert all(path.read_bytes()==data for path,data in sentinelas.items())
print('Upgrade Ubuntu 0.2.2/0.2.3/0.2.4/0.2.5/0.2.6/0.2.8/0.2.9 para '+__version__+' preservou configuração, preferências, checkpoints, pendências e logs; coleta não iniciada.')
