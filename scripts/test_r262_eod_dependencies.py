"""Exercise the actual inline preflight in all three workflows without network."""
import contextlib, io, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
NAMES=('eod-radar.yml','taiex-daily.yml','market-intel-retry-r238.yml')

def preflight(name):
    text=(ROOT/'.github/workflows'/name).read_text(encoding='utf-8')
    body=text.split("<<'PYDEPS'\n",1)[1].split('\n          PYDEPS',1)[0]
    return compile('\n'.join(line[10:] for line in body.splitlines()),name,'exec')

class Dependencies(unittest.TestCase):
    def run_check(self,name,files=None):
        out=io.StringIO(); original=Path.cwd()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(out):
            try:
                os.chdir(ROOT if files is None else tmp)
                if files is not None:
                    Path('scripts').mkdir()
                    for stem,source in files.items(): Path('scripts',stem+'.py').write_text(source,encoding='utf-8')
                exec(preflight(name),{})
            finally: os.chdir(original)
        return out.getvalue()
    def test_all_real_dependencies(self):
        for name in NAMES:
            with self.subTest(workflow=name): self.assertIn('passed',self.run_check(name))
    def test_missing_entry(self):
        for name in NAMES:
            with self.subTest(workflow=name), self.assertRaisesRegex(SystemExit,'dependency check failed'):
                self.run_check(name,{})
    def test_missing_transitive_dependency(self):
        with self.assertRaisesRegex(SystemExit,'dependency check failed'):
            self.run_check('taiex-daily.yml',{'update_taiex_daily':'import local_missing_test\n'})
    def test_syntax_error(self):
        with self.assertRaisesRegex(SystemExit,'dependency check failed'):
            self.run_check('taiex-daily.yml',{'update_taiex_daily':'def broken(:\n'})
    def test_standard_library_and_cycle(self):
        self.assertIn('passed',self.run_check('taiex-daily.yml',{'update_taiex_daily':'import json\nfrom pathlib import Path\nimport local_helper\n','local_helper':'import update_taiex_daily\n'}))

if __name__=='__main__':unittest.main()
