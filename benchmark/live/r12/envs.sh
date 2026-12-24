# envs.sh <repo>.. : one install per JS project, scripts disabled
cd "${R12_WORK:?set it to a folder outside the repository}"; export SRC="${R12_KEY:-$PWD/../r12key}/src"
one(){ r=$1; d=env/$r; mkdir -p $d; [ -f $d/.ok ] && return; git -C "$SRC/$r" archive HEAD | tar -x -C $d 2>/dev/null; cd $d; python -c "import json;p=json.load(open('package.json',encoding='utf-8'));[p.pop(k,None) for k in('packageManager','devEngines','engines')];json.dump(p,open('package.json','w',encoding='utf-8'),indent=1)"
if [ -f pnpm-lock.yaml ]; then timeout 400 pnpm install --ignore-scripts --no-frozen-lockfile --config.confirmModulesPurge=false --config.manage-package-manager-versions=false > ../$r.log 2>&1; else timeout 400 npm install --ignore-scripts --no-audit --no-fund --legacy-peer-deps > ../$r.log 2>&1; fi
c=$?; more=""; case $r in axios) more=vite;; ws) more="yargs@17.7.2 mocha@11";; esac   # what their tests need and their package.json leaves out, or a version that runs on this Node
for m in $more; do [ $c = 0 ] && { timeout 200 npm install --no-save --ignore-scripts --no-audit --no-fund --legacy-peer-deps $m >> ../$r.log 2>&1; c=$?; }; done; [ $c = 0 ] && touch .ok; echo "$r exit $c $(ls node_modules 2>/dev/null | wc -l) modules"; [ $c = 0 ] || tail -3 ../$r.log | cut -c1-200; }
export -f one; printf '%s\n' "$@" | xargs -P 6 -I{} bash -c 'one {}'
