// Local-only preview. Byte ranges let browsers seek in the film and recordings.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const root = fs.realpathSync(__dirname);
const port = Number(process.argv[2] || 8080);
const types = {
  webp:'image/webp', svg:'image/svg+xml', jpg:'image/jpeg', png:'image/png',
  woff2:'font/woff2', css:'text/css', js:'text/javascript', html:'text/html; charset=utf-8',
  bib:'text/plain; charset=utf-8', pdf:'application/pdf', wav:'audio/wav', mp3:'audio/mpeg', mp4:'video/mp4', vtt:'text/vtt'
};
http.createServer((req, res) => {
  function fail(status, headers={}) { res.writeHead(status,headers); res.end(); }
  if (!['GET','HEAD'].includes(req.method)) return fail(405);
  let file, size;
  try {
    const pathname=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname);
    const key=pathname==='/'?'index.html':pathname.slice(1);
    if (!/^(?:index\.html|(?:style|components)\.css|(?:app|links|pendulum|catalog|results|waves)\.js|assets\/[a-zA-Z0-9._/-]+)$/.test(key)) return fail(404);
    file=fs.realpathSync(path.resolve(root,key));
    if(!file.startsWith(root+path.sep))return fail(404);
    const info=fs.statSync(file);
    if (!info.isFile())return fail(404);
    size=info.size;
  } catch {return fail(404)}
  const headers={'Content-Type':types[path.extname(file).slice(1)]||'application/octet-stream',
    'Accept-Ranges':'bytes','Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'};
  let from=0,to=size-1,status=200;
  const parts=(req.headers.range||'').match(/^bytes=(\d*)-(\d*)$/);
  if(parts && (parts[1]||parts[2])) {
    if(!parts[1]) from=Math.max(0,size-Number(parts[2]));
    else { from=Number(parts[1]); if(parts[2])to=Math.min(to,Number(parts[2])); }
    if(from>to)return fail(416,{'Content-Range':'bytes */'+size});
    headers['Content-Range']='bytes '+from+'-'+to+'/'+size;
    status=206;
  }
  headers['Content-Length']=to-from+1;
  res.writeHead(status,headers);
  if(req.method==='HEAD')return res.end();
  const stream=fs.createReadStream(file,{start:from,end:to});
  res.on('close',()=>stream.destroy());
  stream.on('error',()=>res.destroy());
  stream.pipe(res);
}).listen(port,'127.0.0.1',()=>console.log('InverseWorld at http://127.0.0.1:'+port+'/'));
