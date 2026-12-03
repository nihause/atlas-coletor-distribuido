"""Homologação nativa do instalador, sem conectar ao Radar."""
import json,os,subprocess,tempfile
from pathlib import Path
from atlas_worker import __version__
from atlas_worker.config_store import config_path
from atlas_worker.config import default_state_dir

package=next(Path(os.environ['ATLAS_PACKAGES']).glob('*.exe'))
with tempfile.TemporaryDirectory(prefix='atlas-install-') as tmp:
    root=Path(tmp);dest=root/'Aplicativo';config=config_path();config.parent.mkdir(parents=True,exist_ok=True)
    assert not config.exists(), 'Runner deve estar sem configuração Atlas anterior'
    config.write_text('TESTE=preservado\n',encoding='utf-8')
    sentinelas={config:config.read_bytes(),config.parent/'desktop.json':b'{"background":true}',
        default_state_dir()/'tarefas'/'999.json':b'{"tarefa":{"id":999},"lotes_ok":["d0-1"]}',
        default_state_dir()/'pre-importacao'/'teste.json':b'{"publico":"preservar"}',
        default_state_dir()/'logs'/'worker.log':b'log de teste preservado\n'}
    for path,data in sentinelas.items():
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    anteriores=sorted(Path(os.environ['ATLAS_PREVIOUS_PACKAGES']).rglob('*.exe'))
    assert len(anteriores)==5, 'Exigir as cinco versões Windows com pacote'
    for anterior in anteriores:
        subprocess.run([str(anterior),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/DIR='+str(dest)],check=True,timeout=180)
        assert all(path.read_bytes()==data for path,data in sentinelas.items())
        subprocess.run([str(package),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/DIR='+str(dest)],check=True,timeout=180)
        result=root/'resultado.json'
        subprocess.run([str(dest/'atlas-coletor.exe'),'--diagnostico-instalacao',str(result)],check=True,timeout=60)
        data=json.loads(result.read_text(encoding='utf-8'))
        assert data==dict(version=__version__,datajud_default=True,engine_stopped=True,gui=True),data
        assert all(path.read_bytes()==data for path,data in sentinelas.items())
        assert (dest/'unins000.exe').exists()
    shortcuts=list((Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs/ATLAS Coletor').glob('*.lnk'))
    assert shortcuts,'Atalho do menu não foi instalado'
    subprocess.run([str(dest/'unins000.exe'),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'],check=True,timeout=90)
    assert all(path.read_bytes()==data for path,data in sentinelas.items())
    for path in sentinelas:path.unlink()
print('Upgrades 0.2.4/0.2.5/0.2.6/0.2.8/0.2.9, GUI, reinstalação e desinstalação verificados; configuração, preferências, checkpoints, pendências e logs preservados; nenhuma coleta iniciada.')
