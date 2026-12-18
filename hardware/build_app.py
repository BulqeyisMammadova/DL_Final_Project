"""Compile a Balans+Fon panel from the original training archive and frozen YAMNet."""
from __future__ import annotations

import argparse
import base64
import html
import os
from pathlib import Path
import subprocess
from bf_weights import model_bytes, inject_weights, sha, require

ROOT=Path(__file__).resolve().parent
PC=ROOT/'pc'
EXE=ROOT/'setup_src'/'node_modules'/'.bin'/('esbuild.cmd' if os.name=='nt' else 'esbuild')


def template(exe):
    def text(f):
        return (PC/f).read_text(encoding='utf-8')
    def bundle(src):
        js=subprocess.check_output([str(exe),'--minify','--target=chrome110','--bundle',
             '--format=iife','--legal-comments=inline','--platform=browser',
             '--resolve-extensions=.js,.json'],input=text(src).encode(),cwd=PC).decode()
        require('</script' not in js.lower(), 'Gözlənilməz skript sonluğu.')
        return js
    result=text('index.html')
    for tag,value in {
        '__DOORBELL__':base64.b64encode((PC/'doorbell.wav').read_bytes()).decode(),
        '__LICENSE__':html.escape(text('YAMNET-LICENSE.txt')),
        '__WORKER__':bundle('worker.js'),
        '__APP__':bundle('app.js')
    }.items():
        require(result.count(tag)==1, 'Şablon işarəsi fərqlidir: '+tag)
        result=result.replace(tag,value)
    require(result.count('__WEIGHTS__')==result.count('__MODELSHA__')==1, 'Model şablonu yanlışdır.')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results',type=Path,nargs='?',help='NETICE_Modeller.zip or verified weights directory')
    parser.add_argument('yamnet',type=Path,nargs='?',help='Official frozen yamnet.h5')
    parser.add_argument('--esbuild',type=Path,default=EXE)
    parser.add_argument('--template',action='store_true',help='Only bundle the UI and worker to pc/template.html')
    parser.add_argument('--out',type=Path)
    opt=parser.parse_args()
    if opt.template:
        if opt.results or opt.yamnet:
            parser.error('--template does not accept model paths')
        out=opt.out or PC/'template.html'
        payload=template(opt.esbuild.resolve())
    else:
        if not opt.results or not opt.yamnet:
            parser.error('Supply NETICE_Modeller.zip and yamnet.h5')
        blob=model_bytes(opt.results,opt.yamnet)
        payload=inject_weights(template(opt.esbuild.resolve()),blob)
        print('Model SHA-256',sha(blob))
        out=opt.out or PC/'app.html'
    data=payload.encode('utf-8')
    out.write_bytes(data)
    print('Balans+Fon',out,sha(data))


if __name__=='__main__':
    main()
