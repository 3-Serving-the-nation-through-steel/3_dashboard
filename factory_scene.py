"""Illustrated steelworks and the camera path to its cold-rolling building."""
from html import escape


def factory_markup(route):
    markers = "".join(
        (
            f'<button class="factory-marker cold-hotspot" type="button" data-zone="{key}" '
            f'aria-label="{escape(name)} 구역 확대"><span>{escape(name)}</span><i aria-hidden="true">↗</i></button>'
            if key == "cold" else
            f'<span class="factory-marker" data-zone="{key}">{escape(name)}</span>'
        )
        for key, name, _, _ in route
    )
    labels = "".join(f"<li>{escape(name)}</li>" for _, name, _, _ in route)
    return f"""
    <div class="overview">
      <div class="factory-heading">
        <div>
          <div class="eyebrow">고로 기반 판재 생산</div>
          <h2>제철소 한눈에 보기</h2>
          <p>철광석에서 냉연강판까지, 소재가 이동하는 길을 따라가 보세요.</p>
        </div>
        <button type="button" class="factory-enter">냉간압연으로 이동 <span aria-hidden="true">↗</span></button>
      </div>
      <div class="factory-viewport" aria-label="제철소 전경">
        <div class="factory-world">
          <canvas width="1200" height="540" aria-hidden="true"></canvas>
          {markers}
        </div>
        <span class="site-caption">교육용 공장 배치 모식도</span>
        <div class="camera-fade" aria-hidden="true"></div>
      </div>
      <ol class="site-route" aria-label="철강 제조 공정 순서">{labels}</ol>
    </div>
    """


FACTORY_CSS = """
.factory-heading { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; }
.factory-enter { display:inline-flex; align-items:center; gap:12px; border:1px solid var(--rw-accent);
  border-radius:9px; padding:10px 12px; background:var(--rw-accent); color:var(--rw-accent-ink); font-size:.84rem; font-weight:720; }
.factory-enter:hover { background:light-dark(#0c5951,#a2e9dc); }
.factory-viewport { position:relative; overflow:hidden; isolation:isolate; margin-top:14px; aspect-ratio:20/9;
  border-radius:13px; border:1px solid var(--rw-line); background:var(--rw-bg); }
.factory-world { position:absolute; inset:0; transform-origin:0 0; container-type:inline-size; }
.factory-world canvas { display:block; width:100%; height:100%; }
.factory-marker { position:absolute; z-index:1; white-space:nowrap; transform:translate(-50%,-100%);
  padding:4px 8px; background:var(--rw-surface); color:var(--rw-ink); border:1px solid #587582; border-radius:6px;
  box-shadow:0 2px 5px #0a121999; font-size:clamp(.65rem,1.45vw,.82rem); font-weight:750; line-height:1.15; }
.factory-marker::after { content:''; position:absolute; left:50%; top:100%; width:1px;
  height:8px; background:#88a1ae; }
.cold-hotspot { display:flex; gap:6px; align-items:center; z-index:2; color:#fff; padding:7px 9px;
  background:#20534f; border-color:var(--rw-accent); box-shadow:0 0 0 3px #75decb33,0 4px 10px #071a2099; cursor:zoom-in; }
.cold-hotspot::before { content:''; position:absolute; top:calc(100% + 4px); left:50%;
  width:16.8cqw; height:9.5cqw; transform:translateX(-50%);
  clip-path:polygon(36% 0,98% 30%,98% 71%,61% 100%,2% 67%,2% 23%); }
.cold-hotspot::after { height:10px; background:var(--rw-accent); }
.cold-hotspot:hover { background:#2a655e; }
.cold-hotspot:hover::before { background:#75decb38; }
.cold-hotspot i { font-style:normal; color:#b9f2e7; }
.site-caption { position:absolute; bottom:10px; left:12px; color:var(--rw-muted); background:var(--rw-surface);
  border:1px solid var(--rw-line); border-radius:5px; padding:3px 6px; font-size:.68rem; }
.site-route { display:flex; flex-wrap:wrap; gap:6px 15px; padding:0; margin:12px 0 0;
  color:var(--rw-muted); list-style:none; font-size:.81rem; font-weight:640; }
.site-route li { position:relative; }
.site-route li + li::before { content:'›'; position:absolute; left:-10px; color:#8098a6; }
.site-route li:nth-child(6) { color:var(--rw-accent); font-weight:800; }
.camera-fade { position:absolute; inset:0; z-index:3; pointer-events:none; opacity:0; background:var(--rw-bg); }
.process-lab[data-view="approaching"] .factory-marker:not(.cold-hotspot),
.process-lab[data-view="departing"] .factory-marker:not(.cold-hotspot) { opacity:0; transition:opacity .23s; }
.process-lab[data-view="approaching"] .cold-hotspot { opacity:0; transition:opacity .22s .28s; }
.process-lab[data-view="approaching"] .site-caption { opacity:0; }
.lab-detail.revealed { animation: reveal-line .32s ease-out both; }
@keyframes reveal-line { from { opacity:.18; } to { opacity:1; } }
@media (max-width: 690px) {
    .factory-viewport { aspect-ratio:5/3; }
    .factory-world { inset:0 auto; width:133%; left:-18%; }
    .factory-marker { padding:3px 4px; font-size:.61rem; }
    .cold-hotspot { padding:5px 6px; }
    .site-caption { bottom:5px; left:6px; font-size:.58rem; }
}
@media (max-width: 430px) {
    .factory-marker:not(.cold-hotspot) { display:none; }
}
"""


FACTORY_JS = """
const SITE_W = 1200;
const SITE_H = 540;
const ZONES = {
    iron: [132, 87, 104], steel: [298, 87, 72], cast: [478, 94, 55],
    hot: [673, 110, 53], pickle: [724, 304, 50], cold: [512, 338, 67],
    finish: [280, 343, 53],
};

function project(x, y, z = 0) {
    return [544 + (x - y) * .78, 112 + (x + y) * .31 - z];
}

function paintSite(canvas, lightMode) {
    const themeColor = (light, dark) => lightMode ? light : dark;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = SITE_W * ratio;
    canvas.height = SITE_H * ratio;
    const ctx = canvas.getContext('2d');
    ctx.scale(ratio, ratio);
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';

    function shape(points, fill, stroke, width = 1) {
        ctx.beginPath();
        points.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
        if (fill) { ctx.closePath(); ctx.fillStyle = fill; ctx.fill(); }
        if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = width; ctx.stroke(); }
    }

    function plane(points, fill, stroke, width) {
        shape(points.map(point => project(...point)), fill, stroke, width);
    }

    function patch(x, y, w, d, color, stroke, width) {
        plane([[x,y], [x+w,y], [x+w,y+d], [x,y+d]], color, stroke, width);
    }

    function block(x, y, w, d, h, colors, z = 0) {
        const [roof, front, side] = colors;
        plane([[x,y+d,z], [x+w,y+d,z], [x+w,y+d,z+h], [x,y+d,z+h]], front, '#53748650');
        plane([[x+w,y,z], [x+w,y+d,z], [x+w,y+d,z+h], [x+w,y,z+h]], side, '#53748650');
        plane([[x,y,z+h], [x+w,y,z+h], [x+w,y+d,z+h], [x,y+d,z+h]], roof, '#6f95ac62');
    }

    function hall(x, y, w, d, h, roof, accent) {
        patch(x-10,y-8,w+20,d+25,'#a6b6bd');
        block(x,y,w,d,h,[roof,'#90a9b8','#607f93']);
        plane([[x+3,y+d,h-5], [x+w-3,y+d,h-5]], null, accent, 2.5);
        for (let pos = 9; pos < w-10; pos += 14) {
            plane([[x+pos,y+d,6], [x+pos,y+d,h-9]], null, '#aac2cc', .65);
        }
        for (let pos = 18; pos < w-16; pos += 32) {
            plane([[x+pos,y+11,h+.2], [x+pos+5,y+11,h+.2], [x+pos+5,y+d-11,h+.2], [x+pos,y+d-11,h+.2]], '#ecf6f9c9');
        }
        for (let pos = 18; pos < w-14; pos += 34) {
            plane([[x+pos,y+d+.1,3], [x+pos+13,y+d+.1,3], [x+pos+13,y+d+.1,13], [x+pos,y+d+.1,13]], '#45677c');
        }
    }

    function ellipse(cx, cy, rx, ry, color, stroke) {
        ctx.beginPath();
        ctx.ellipse(cx,cy,rx,ry,0,0,2*Math.PI);
        ctx.fillStyle = color;
        ctx.fill();
        if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1; ctx.stroke(); }
    }

    function cylinder(x,y,r,h,body,top) {
        const [cx,cy] = project(x,y);
        const rx = r * 1.04, ry = r * .44;
        ellipse(cx+4,cy+3,rx,ry,'#32506533');
        ellipse(cx,cy,rx,ry,body);
        ctx.fillStyle = body;
        ctx.fillRect(cx-rx,cy-h,rx*2,h);
        ellipse(cx,cy-h,rx,ry,top,body);
        ellipse(cx,cy-h,rx*.53,ry*.56,body);
    }

    function stacks(x,y) {
        for (let i = 0; i < 3; i++) {
            const at = x + i * 20;
            cylinder(at,y,6,65+i*7,'#7597a7','#c5d9df');
            const [cx,cy] = project(at,y,47+i*7);
            ctx.fillStyle = '#a75e53';
            ctx.fillRect(cx-6,cy-3,12,4);
        }
    }

    function yardCoils(x,y) {
        patch(x-9,y-9,72,44,'#c5d2d7','#a8bac1');
        for (let row=0; row<2; row++) {
            for (let column=0; column<4; column++) {
                const [cx,cy] = project(x+column*16,y+row*17,5);
                ellipse(cx,cy,6,5,'#6d8b9b','#426579');
                ellipse(cx,cy,2.7,2.2,'#b7cdd7');
            }
        }
    }

    function cypress(x,y) {
        const [cx,cy] = project(x,y);
        ellipse(cx+4,cy+1,7,3,'#40675e32');
        ctx.fillStyle = '#587f71';
        ctx.fillRect(cx-1,cy-8,2,9);
        ellipse(cx,cy-10,5,8,'#77a598');
        ellipse(cx-1,cy-12,3,6,'#9abdaf');
    }

    function transfer(points, palette) {
        plane(points.map(([x,y]) => [x,y,1]),null,palette[0],9);
        const deck = points.map(([x,y]) => [x,y,6]);
        plane(deck,null,palette[1],4.4);
        ctx.setLineDash([2,8]);
        plane(deck,null,palette[2],1.5);
        ctx.setLineDash([]);
    }

    const sky = ctx.createLinearGradient(0,0,0,SITE_H);
    sky.addColorStop(0,themeColor('#e6f1f7','#203542'));
    sky.addColorStop(1,themeColor('#d8e7ef','#142530'));
    ctx.fillStyle = sky;
    ctx.fillRect(0,0,SITE_W,SITE_H);
    const gridColor = themeColor('#b3cbd737','#66889940');
    for (let offset=-620; offset < 1500; offset += 52) {
        shape([[offset,0],[offset+990,540]],null,gridColor);
        shape([[offset,0],[offset-990,540]],null,gridColor);
    }
    plane([[0,-18,-10], [817,-18,-10], [817,493,-10], [0,493,-10]],themeColor('#829aa65c','#0c161fc0'));
    plane([[0,480,0], [805,480,0], [805,480,-10], [0,480,-10]],themeColor('#a8bdc5','#273b44'));
    plane([[805,0,0], [805,480,0], [805,480,-10], [805,0,-10]],themeColor('#95adb6','#233641'));
    patch(0,0,805,480,themeColor('#cdd9da','#354b55'),themeColor('#aec3cc','#59707a'));
    patch(17,17,771,446,themeColor('#dce4e3','#485f65'),themeColor('#b9cbce','#657b80'));
    patch(38,210,734,61,themeColor('#b0c1c9','#304752'));
    patch(27,24,22,423,themeColor('#adbec6','#304752'));
    patch(755,25,27,430,themeColor('#aebfc8','#304752'));
    patch(50,420,703,24,themeColor('#b7c9ce','#3b5159'));
    ctx.setLineDash([6,7]);
    plane([[47,241,.4],[767,241,.4]],null,themeColor('#eef4f5','#9eb6c0'),1.5);
    plane([[767,37,.4],[767,437,.4]],null,themeColor('#eaf1f3','#9eb6c0'),1.1);
    ctx.setLineDash([]);
    for (const [x,y,w,d] of [[60,28,150,14],[300,28,250,14],[53,275,99,65],[144,449,130,9],[397,448,172,10]]) {
        patch(x,y,w,d,themeColor('#b9d1c5','#48675a'));
    }
    for (let x=160; x<275; x+=15) cypress(x,452);
    for (let x=417; x<568; x+=16) cypress(x,453);
    for (let y=287; y<335; y+=14) cypress(61,y);

    const hotPath = ['#9c8b81','#b57251','#ffd3a4'];
    const coldPath = ['#668e9a','#0089a5','#b1f3ff'];
    transfer([[136,144],[136,193],[295,193],[295,145]],hotPath);
    transfer([[302,146],[302,193],[470,193],[470,146]],hotPath);
    transfer([[476,146],[476,192],[649,192],[649,151]],hotPath);
    transfer([[680,153],[680,202],[722,202],[722,290]],hotPath);
    transfer([[693,333],[640,333],[640,385],[586,385]],coldPath);
    transfer([[459,376],[432,376],[432,402],[343,402],[343,363]],coldPath);

    block(67,50,136,112,12,['#a3b8c5','#788e9d','#5e7c91']);
    block(93,81,88,70,44,['#a9bbc6','#7e9dac','#668696']);
    stacks(88,67);
    cylinder(140,99,23,68,'#7695a4','#b7cbd2');
    cylinder(140,99,15,91,'#678797','#c2d3d9');
    cylinder(174,124,12,47,'#718c9c','#bdcdd3');
    block(152,58,45,22,15,['#b9cad1','#8ba2ac','#75919c']);
    hall(233,55,130,105,51,'#b9cbd3','#c88c6b');
    stacks(325,68);
    cylinder(250,137,11,18,'#8ea9b9','#c5d6dc');
    hall(389,65,159,94,40,'#bacbd4','#c28e73');
    block(423,79,109,27,7,['#a4bac7','#7b98aa','#6f8d9e'],40);
    hall(568,74,161,93,44,'#bcccd4','#cb8668');
    stacks(673,86);
    block(736,97,20,20,18,['#abbfc9','#8ba6b4','#66899b']);
    block(356,206,43,57,8,['#c4d5db','#739aa9','#7893a5']);
    block(538,202,52,59,8,['#c4d5db','#739aa9','#7893a5']);
    for (const [x,y] of [[70,229],[205,228],[604,248],[230,401]]) {
        block(x,y,21,8,7,['#eff4f5','#829daf','#577c8b']);
        block(x+20,y,7,8,6,['#98b9c9','#688da0','#506d80']);
    }

    hall(224,305,124,78,36,'#becfd4','#8cb6b5');
    block(252,320,67,30,7,['#a3bec7','#7c9eab','#638795'],36);
    yardCoils(168,367);
    patch(413,282,194,130,'#a9dce5','#007c9b',2.2);
    patch(418,287,184,119,'#c2e6eb','#75bace');
    hall(435,300,152,87,51,'#81b9ce','#167e9c');
    block(467,315,97,46,8,['#b5dce7','#7db0c4','#5f91a7'],51);
    plane([[448,377,51.5],[574,377,51.5]],null,'#d2f8ff',2);
    block(572,353,25,29,18,['#a8d0df','#85aebf','#4d8199']);
    hall(656,276,95,82,38,'#b8cbd3','#58a6af');
    for (const [x,y] of [[676,292],[692,298],[707,304]]) {
        cylinder(x,y,6.5,8,'#7498a4','#c3e3e5');
    }
    yardCoils(622,373);
}

function wireCamera({root, parentElement, onEnter, onReturn}) {
    const find = selector => parentElement.querySelector(selector);
    const overview = find('.overview');
    const world = find('.factory-world');
    const viewport = find('.factory-viewport');
    const fade = find('.camera-fade');
    const detail = find('.lab-detail');
    const launch = find('.factory-enter');
    const hotspot = find('.cold-hotspot');
    const back = find('.overview-return');
    const motionOff = matchMedia('(prefers-reduced-motion: reduce)');
    const [targetX,targetY] = project(...ZONES.cold);
    let animations = [];

    const themeRoot = document.documentElement;
    const canvas = find('canvas');
    function paintTheme() {
        const theme = themeRoot.dataset.rwTheme || 'dark';
        if (world.dataset.drawnTheme === theme) return;
        paintSite(canvas, theme === 'light');
        world.dataset.drawnTheme = theme;
    }
    const themeObserver = new MutationObserver(paintTheme);
    themeObserver.observe(themeRoot, {attributes:true, attributeFilter:['data-rw-theme']});
    paintTheme();

    if (!world.dataset.drawn) {
        world.dataset.drawn = 'true';
        for (const [key, point] of Object.entries(ZONES)) {
            const [x,y] = project(...point);
            const marker = find('[data-zone="' + key + '"]');
            marker.style.left = x / SITE_W * 100 + '%';
            marker.style.top = y / SITE_H * 100 + '%';
        }
    }

    function cameraStop(scale, x, y) {
        const aimX = x / SITE_W * world.offsetWidth + world.offsetLeft;
        const aimY = y / SITE_H * world.offsetHeight;
        const shiftX = viewport.clientWidth * .5 - aimX;
        const shiftY = viewport.clientHeight * .47 - aimY;
        const translateX = shiftX - (scale-1) * (aimX - world.offsetLeft);
        const translateY = shiftY - (scale-1) * aimY;
        return 'translate(' + translateX + 'px,' + translateY + 'px) scale(' + scale + ')';
    }

    function travel(direction) {
        if (motionOff.matches) return Promise.resolve();
        const transforms = [
            {transform:'translate(0,0) scale(1)', offset:0},
            {transform:cameraStop(1.3,(SITE_W/2+targetX)/2,targetY*.77), offset:.34},
            {transform:cameraStop(viewport.clientWidth < 500 ? 4.6 : 5.6,targetX,targetY), offset:1},
        ];
        const camera = world.animate(transforms, {
            duration: direction === 'reverse' ? 770 : 1140,
            direction, easing:'cubic-bezier(.42,.1,.32,1)', fill:'both',
        });
        const veil = fade.animate([{opacity:0},{opacity:0,offset:.67},{opacity:1}], {
            duration:direction === 'reverse' ? 770 : 1140, direction, fill:'both',
        });
        animations = [camera,veil];
        return camera.finished;
    }

    function stopTravel() {
        animations.forEach(animation => animation.cancel());
        animations = [];
    }

    async function enter(event) {
        if (root.dataset.view !== 'overview') return;
        root.dataset.launch = event.currentTarget === hotspot ? 'hotspot' : 'button';
        root.dataset.view = 'approaching';
        try { await travel('normal'); } catch { return; }
        overview.hidden = true;
        detail.hidden = false;
        detail.classList.add('revealed');
        root.dataset.view = 'detail';
        stopTravel();
        detail.querySelector('h2').focus({preventScroll:true});
        onEnter();
    }

    async function leave() {
        if (root.dataset.view !== 'detail') return;
        onReturn();
        detail.hidden = true;
        detail.classList.remove('revealed');
        overview.hidden = false;
        root.dataset.view = 'departing';
        try { await travel('reverse'); } catch { return; }
        root.dataset.view = 'overview';
        stopTravel();
        (root.dataset.launch === 'hotspot' ? hotspot : launch).focus({preventScroll:true});
    }

    launch.onclick = hotspot.onclick = enter;
    back.onclick = leave;
    if (!root.dataset.view) root.dataset.view = 'overview';
    return () => {
        themeObserver.disconnect();
        stopTravel();
        if (root.dataset.view === 'approaching' || root.dataset.view === 'departing') {
            root.dataset.view = 'overview';
            overview.hidden = false;
            detail.hidden = true;
        }
    };
}
"""
