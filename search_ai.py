import urllib.request
import urllib.parse
import re

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
q = 'Parakeet AI interview cheat undetected'
url = 'https://html.duckduckgo.com/html/?q=' + urllib.parse.quote(q)
req = urllib.request.Request(url, headers=headers)
html = urllib.request.urlopen(req).read().decode('utf-8')
print("HTML LENGTH: ", len(html))
links = re.findall(r'href=[\'"]([^\'"]+)[\'"]', html)
for l in links:
    if 'url=' in l or 'http' in l:
        print(l)
