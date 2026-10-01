// Trusted CONNECT relay: IPv4 public destinations only, no direct candidate egress.
'use strict';
const http = require('node:http');
const net = require('node:net');
const https = require('node:https');
function resolvePublic(host) {
  return new Promise((resolve,reject) => {
    // Fixed public resolver bootstrap avoids host search domains and fake-IP DNS.
    const req = https.get({host:'1.1.1.1', servername:'cloudflare-dns.com',
      path:'/dns-query?name=' + encodeURIComponent(host) + '&type=A',
      headers:{accept:'application/dns-json'}}, res => {
      let body = '';
      res.on('data', value => {body += value; if (body.length > 65536) req.destroy();});
      res.on('end', () => {
        try {
          if (res.statusCode !== 200) throw new Error('DNS status');
          const result = JSON.parse(body);
          if (result.Status !== 0) throw new Error('DNS response');
          resolve((result.Answer || []).filter(x=>x.type===1).map(x=>({address:x.data})));
        } catch (error) {reject(error);}
      });
    });
    req.setTimeout(10000, ()=>req.destroy(new Error('DNS timeout')));
    req.on('error',reject);
  });
}
function publicIPv4(address) {
  if (net.isIP(address) !== 4) return false;
  const [a,b,c] = address.split('.').map(Number);
  return !(a === 0 || a === 10 || a === 127 || a >= 224 ||
    (a === 100 && b >= 64 && b <= 127) || (a === 169 && b === 254) ||
    (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) ||
    (a === 192 && b === 0 && (c === 0 || c === 2)) || (a === 192 && b === 88 && c === 99) ||
    (a === 198 && (b === 18 || b === 19)) || (a === 198 && b === 51 && c === 100) ||
    (a === 203 && b === 0 && c === 113));
}
if (require.main === module) {
  let active = 0, bytes = 0;
  const server = http.createServer((req,res) => {res.writeHead(403); res.end();});
  // Finite relay lifetime also bounds orphan execution after a controller crash.
  setTimeout(() => process.exit(0), 300000);
  server.on('connect', async (req, client, head) => {
    const match = /^([a-z0-9.-]{1,253}):443$/i.exec(req.url || '');
    if (!match || active >= 8 || bytes > 128 * 1024 * 1024) {
      client.end('HTTP/1.1 403 Forbidden\r\n\r\n'); return;
    }
    active++;
    let upstream;
    const close = () => {client.destroy(); if (upstream) upstream.destroy();};
    client.once('close', () => {active--; if (upstream) upstream.destroy();});
    client.on('error', close);
    const timer = setTimeout(close, 180000);
    client.once('close', () => clearTimeout(timer));
    try {
      const entries = net.isIP(match[1]) ? [{address:match[1]}] :
        await resolvePublic(match[1]);
      if (!entries.length || entries.some(x => !publicIPv4(x.address)) || client.destroyed) {
        client.end('HTTP/1.1 403 Forbidden\r\n\r\n'); return;
      }
      // Pin the resolved address for this connection; never resolve it a second time.
      upstream = net.connect({host:entries[0].address, port:443});
      upstream.setTimeout(30000, close);
      upstream.on('error', close);
      upstream.once('connect', () => {
        client.write('HTTP/1.1 200 Connection Established\r\n\r\n');
        if (head.length) upstream.write(head);
        client.pipe(upstream); upstream.pipe(client);
      });
      for (const socket of [client, upstream]) socket.on('data', chunk => {
        bytes += chunk.length; if (bytes > 128 * 1024 * 1024) close();
      });
    } catch (_) {client.end('HTTP/1.1 403 Forbidden\r\n\r\n');}
  });
  server.listen(3128, '0.0.0.0');
}
module.exports = {publicIPv4};
