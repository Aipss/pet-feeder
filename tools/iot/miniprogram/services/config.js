// Windows developer simulator only. Change profile explicitly, then recompile.
const profile = 'ONENET_LIVE'
const ports={LOCAL_MOCK:8765,D01_HOST:8766,ONENET_LIVE:8768}
module.exports={profile,base:'http://127.0.0.1:'+ports[profile]}
