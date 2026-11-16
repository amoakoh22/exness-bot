#!/bin/bash
# usage: extract_books.sh /path/to/books.zip  -> unzips to /workspace/books, converts pdf/epub to .txt, prints inventory
set -e
Z="$1"; cd /workspace/books
unzip -q -o "$Z" -d /workspace/books
find . -type f \( -iname '*.pdf' -o -iname '*.epub' -o -iname '*.mobi' \) | while read -r f; do
  case "${f,,}" in
    *.pdf) pdftotext -layout "$f" "${f%.*}.txt" ;;
    *.epub) python3 - "$f" <<'P'
import sys,zipfile,re,html
f=sys.argv[1]; z=zipfile.ZipFile(f); out=[]
for n in sorted(z.namelist()):
    if n.lower().endswith(('.xhtml','.html','.htm')):
        t=re.sub(r'<(script|style).*?</\1>','',z.read(n).decode('utf8','ignore'),flags=re.S)
        out.append(html.unescape(re.sub(r'<[^>]+>',' ',t)))
open(f.rsplit('.',1)[0]+'.txt','w').write('\n'.join(out))
P
    ;;
  esac
done
find . -type f ! -name '*.txt' | sort
