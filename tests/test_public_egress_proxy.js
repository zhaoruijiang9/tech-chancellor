'use strict';
const assert = require('node:assert/strict');
const {publicIPv4} = require('../src/pti/public_egress_proxy.js');
for (const address of ['127.0.0.1','10.0.0.1','172.16.0.1','172.31.255.255','192.168.1.1',
  '169.254.169.254','100.64.0.1','198.18.0.1','198.19.255.255','0.0.0.0','224.0.0.1',
  '255.255.255.255','192.0.2.1','198.51.100.1','203.0.113.1','::1','::ffff:127.0.0.1',
  'localhost','2130706433','127.1','0x7f000001']) assert.equal(publicIPv4(address), false, address);
for (const address of ['1.1.1.1','8.8.8.8','104.16.26.34']) assert.equal(publicIPv4(address), true, address);
console.log('Public IPv4 policy: 22 denied, 3 public accepted');
