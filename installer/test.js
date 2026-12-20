const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const script = fs.readFileSync(__dirname + '/Distribution.xml','utf8').split('<![CDATA[')[1].split(']]>')[0];
for (const lib of [true,false]) for (const helper of [true,false]) {
    const files = new Set();
    if (lib) files.add('/usr/local/lib/libfuse-t.dylib');
    if (helper) files.add('/Library/Frameworks/fuse_t.framework/Resources/go-nfsv4');
    const my = {result:{}};
    const system = {files:{fileExistsAtPath:path=>files.has(path)}};
    assert.equal(vm.runInNewContext(script+';checkFuseT()', {my,system}), lib && helper);
    if (!lib || !helper) assert.equal(my.result.type, 'Warning');
}
