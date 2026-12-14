const stopsX = [-9.15, -6, -3, 0, 3, 6, 9.15];
const stripY = 1.94;
const colors = {
    floor: [.16, .23, .27], grid: [.21, .29, .33], rail: [.32, .41, .45],
    foundation: [.24, .33, .37], frame: [.31, .44, .47], edge: [.44, .57, .59],
    steel: [.59, .67, .72], bearing: [.37, .46, .51], dark: [.18, .24, .27],
    motor: [.29, .43, .40], strip: [.58, .67, .72], gold: [.68, .52, .27],
    guide: [.34, .53, .55], active: [.44, .84, .74], motion: [.75, .91, .93],
};

const vertexSource = `
    attribute vec3 aPoint, aNormal;
    uniform vec3 uCenter, uSize, uForward, uRight, uUp;
    uniform mediump vec3 uEye;
    uniform vec2 uSpin, uLens;
    varying mediump vec3 vNormal, vWorld, vLocal, vSurface;
    vec3 turn(vec3 p) {
        return vec3(p.x * uSpin.x - p.y * uSpin.y, p.x * uSpin.y + p.y * uSpin.x, p.z);
    }
    void main() {
        vLocal = aPoint;
        vSurface = aNormal;
        vNormal = turn(aNormal / uSize);
        vWorld = uCenter + turn(aPoint * uSize);
        vec3 view = vWorld - uEye;
        float depth = dot(view, uForward);
        gl_Position = vec4(dot(view, uRight) * uLens.x, dot(view, uUp) * uLens.y,
            1.005 * depth - .50, depth);
    }
`;

const fragmentSource = `
    precision mediump float;
    uniform mediump vec3 uEye;
    uniform vec3 uColor;
    uniform float uMetal, uHeat, uWater, uTime;
    varying mediump vec3 vNormal, vWorld, vLocal, vSurface;
    void main() {
        if (uWater > .5) {
            vec2 p = vWorld.xz;
            float wave = .52 + .48 * sin(p.y*6.4 + p.x*.11 + sin(p.x*1.4 + p.y*.67)*.54 - uTime*2.1);
            float glimmer = smoothstep(.88,1.0,wave) * (.56+.44*sin(p.x*1.7+p.y*2.3));
            vec3 sea = uColor * (.86 + .13*sin(p.y*.18+p.x*.05)) + vec3(.030,.060,.075)*glimmer;
            gl_FragColor = vec4(sea,1.0);
            return;
        }
        vec3 normal = normalize(vNormal);
        vec3 light = normalize(vec3(-.65, .95, .65));
        vec3 fill = normalize(vec3(.55, .55, -.90));
        float lambert = max(dot(normal, light), 0.0);
        float rim = max(dot(normal, fill), 0.0);
        vec3 view = normalize(uEye - vWorld);
        float glint = pow(max(dot(normal, normalize(light + view)), 0.0), mix(16.0, 45.0, uMetal));
        float brushed = .97 + .03 * sin(vWorld.z * 74.0 + vWorld.x * 7.0);
        float endFace = step(.95, abs(vSurface.z)) * uMetal;
        float ring = .86 + .14 * smoothstep(.1, .4, fract(length(vLocal.xy) * 25.0));
        float angle = atan(vLocal.y, vLocal.x);
        float mark = .25 * (1.0 - smoothstep(.016, .06, abs(sin(angle * 2.0))))
            * step(.28, length(vLocal.xy)) * endFace;
        vec3 surface = uColor * mix(1.0, brushed, .4 + uMetal * .6) * mix(1.0, ring, endFace);
        vec3 color = surface * (.55 + .39 * lambert + .18 * rim) +
            vec3(.72, .84, .94) * (glint * (.065 + uMetal * .30) + mark);
        gl_FragColor = vec4(color + uColor * (.42 * uHeat), 1.0);
    }
`;

function triangle(target, points, normals) {
    for (let i = 0; i < 3; i++) target.push(...points[i], ...normals[i]);
}

function quad(target, points, normal) {
    triangle(target, [points[0], points[1], points[2]], [normal, normal, normal]);
    triangle(target, [points[0], points[2], points[3]], [normal, normal, normal]);
}

function boxMesh() {
    const vertices = [];
    const a = -.5, b = .5;
    quad(vertices, [[a,a,b],[b,a,b],[b,b,b],[a,b,b]], [0,0,1]);
    quad(vertices, [[b,a,a],[a,a,a],[a,b,a],[b,b,a]], [0,0,-1]);
    quad(vertices, [[b,a,b],[b,a,a],[b,b,a],[b,b,b]], [1,0,0]);
    quad(vertices, [[a,a,a],[a,a,b],[a,b,b],[a,b,a]], [-1,0,0]);
    quad(vertices, [[a,b,b],[b,b,b],[b,b,a],[a,b,a]], [0,1,0]);
    quad(vertices, [[a,a,a],[b,a,a],[b,a,b],[a,a,b]], [0,-1,0]);
    return vertices;
}

function footprintMesh(outline) {
    const vertices = [];
    const points = (height) => outline.map(([x,z]) => [x,height,z]);
    const top = points(.5), bottom = points(-.5);
    for (let i=1; i<top.length-1; i++) {
        triangle(vertices,[top[0],top[i],top[i+1]],[[0,1,0],[0,1,0],[0,1,0]]);
    }
    for (let i=0; i<outline.length; i++) {
        const j = (i+1)%outline.length;
        const [ax,az] = outline[i], [bx,bz] = outline[j];
        quad(vertices,[top[i],top[j],bottom[j],bottom[i]],normalise([bz-az,0,ax-bx]));
    }
    return vertices;
}

function gableMesh() {
    const vertices = [];
    const left = [[-.5,-.5,-.5],[-.5,.5,0],[-.5,-.5,.5]];
    const right = left.map(([,y,z]) => [.5,y,z]);
    triangle(vertices,left,[[-1,0,0],[-1,0,0],[-1,0,0]]);
    triangle(vertices,right,[[1,0,0],[1,0,0],[1,0,0]]);
    quad(vertices,[left[0],right[0],right[1],left[1]],[0,.45,-.89]);
    quad(vertices,[left[1],right[1],right[2],left[2]],[0,.45,.89]);
    return vertices;
}

function cylinderMesh(inner=0) {
    const vertices = [];
    const segments = 36;
    for (let i = 0; i < segments; i++) {
        const angle = i * 2 * Math.PI / segments;
        const next = (i + 1) * 2 * Math.PI / segments;
        const n = [Math.cos(angle), Math.sin(angle), 0];
        const m = [Math.cos(next), Math.sin(next), 0];
        const a = [.5*n[0], .5*n[1], -.5], b = [.5*m[0], .5*m[1], -.5];
        const c = [a[0], a[1], .5], d = [b[0], b[1], .5];
        triangle(vertices, [a,b,d], [n,m,m]);
        triangle(vertices, [a,d,c], [n,m,n]);
        if (inner === 0) {
            triangle(vertices, [[0,0,-.5], a, b], [[0,0,-1],[0,0,-1],[0,0,-1]]);
            triangle(vertices, [[0,0,.5], c, d], [[0,0,1],[0,0,1],[0,0,1]]);
        } else {
            const inset = ([x,y,z]) => [inner*x,inner*y,z];
            const e = inset(a), f = inset(b), g = inset(c), h = inset(d);
            const inwardN = [-n[0],-n[1],0], inwardM = [-m[0],-m[1],0];
            quad(vertices, [a,b,f,e], [0,0,-1]);
            quad(vertices, [g,h,d,c], [0,0,1]);
            triangle(vertices, [e,g,h], [inwardN,inwardN,inwardM]);
            triangle(vertices, [e,h,f], [inwardN,inwardM,inwardM]);
        }
    }
    return vertices;
}

function towerMesh(cylinder) {
    const vertices = [];
    for (let i = 0; i < cylinder.length; i += 3) {
        vertices.push(cylinder[i], cylinder[i+2], -cylinder[i+1]);
    }
    return vertices;
}

function stoneMesh() {
    const vertices = [];
    const rim = [[-.42,.02,.23],[-.27,.05,-.38],[.22,-.01,-.43],[.47,.12,-.08],[.29,.07,.46],[-.19,.01,.46]];
    const peaks = [[.06,.44,.02],[-.01,-.39,.05]];
    for (let i=0; i<rim.length; i++) {
        const a = rim[i], b = rim[(i+1)%rim.length];
        for (const [first, second, summit] of [[b,a,peaks[0]],[a,b,peaks[1]]]) {
            const from = second.map((n,axis) => n-first[axis]);
            const towards = summit.map((n,axis) => n-first[axis]);
            const normal = normalise(cross(from,towards));
            triangle(vertices,[first,second,summit],[normal,normal,normal]);
        }
    }
    return vertices;
}

function makeScene() {
    const items = [];
    const box = (center, size, color, station) => items.push({shape: "box", center, size, color, station});
    const drum = (x, y, z, radius, width, color, speed=0) => items.push({
        shape: "cylinder", center: [x, y, z], size: [2*radius, 2*radius, width], color, speed,
    });
    box([0,-.16,0], [24,.32,7.2], colors.floor);
    for (let x = -11; x <= 11; x++) box([x,.003,0], [.014,.008,7.10], colors.grid);
    for (const side of [-1, 1]) {
        box([0,.015,side*2.12], [23,.030,.05], colors.rail);
        box([0,.012,side*2.83], [23,.024,.035], colors.gold);
        for (let x = -11; x <= 11; x++) box([x,.013,side*3.04], [.52,.022,.036], colors.gold);
    }
    const thicknesses = [.26, .223, .184, .149, .117, .090];
    for (let i = 0; i < 6; i++) {
        const a = stopsX[i], b = stopsX[i + 1];
        box([(a + b)/2, stripY, 0], [b - a, thicknesses[i], 1.24], colors.strip);
    }
    for (let i = 1; i <= 5; i++) {
        const x = stopsX[i];
        const work = .34, backup = .47;
        const speed = 2.3 + i * .28;
        const nip = (thicknesses[i-1] + thicknesses[i]) / 4;
        box([x,.12,0], [2.04,.24,3.26], colors.foundation);
        box([x,3.66,0], [1.68,.21,2.60], colors.edge);
        for (const side of [-1, 1]) {
            const z = side * 1.14;
            for (const dx of [-.64, .64]) {
                box([x+dx,1.93,z], [.27,3.37,.36], colors.frame);
                box([x+dx,.37,z], [.41,.28,.51], colors.edge);
                box([x+dx,3.43,z], [.39,.36,.49], colors.foundation);
            }
            box([x,.65,z], [1.57,.29,.30], colors.frame);
            box([x,3.4,z], [1.57,.14,.37], colors.frame);
            box([x,.27,side*1.59], [1.62,.10,.10], colors.guide, i);
            box([x+.60,2.10,z+side*.215], [.17,.15,.04], colors.gold);
            box([x,3.88,side*.67], [.55,.24,.49], colors.bearing);
        }
        for (const dir of [-1, 1]) {
            const workY = stripY + dir * (work + nip);
            const backupY = workY + dir * (work + backup);
            drum(x, workY, 0, work, 1.84, colors.steel, dir*speed);
            drum(x, backupY, 0, backup, 1.65, colors.bearing, -dir*speed*work/backup);
            drum(x, workY, 0, .17, 2.30, colors.steel, dir*speed);
            drum(x, backupY, 0, .21, 2.26, colors.steel, -dir*speed*work/backup);
        }
        box([x,.43,-2.04], [1.06,.42,.83], colors.foundation);
        drum(x, .88, -2.02, .37, .71, colors.motor);
        drum(x, .88, -2.42, .32, .12, colors.bearing);
    }
    for (const i of [0, 6]) {
        const x = stopsX[i], y = 1.05;
        box([x,.12,0], [2.28,.24,2.96], colors.foundation);
        for (const side of [-1, 1]) {
            box([x,.55,side*1.03], [.63,.84,.40], colors.frame);
            box([x,.28,side*1.43], [1.7,.10,.10], colors.guide, i);
        }
        drum(x, y, 0, .89, 1.46, colors.steel, -1.8);
        drum(x, y, 0, .27, 1.51, colors.dark, -1.8);
        drum(x, y, 0, .14, 2.30, colors.bearing, -1.8);
    }
    box([7.74,2.23,-.86], [.23,1.08,.29], colors.frame);
    box([7.74,2.67,0], [.30,.17,1.84], colors.edge);
    box([7.74,2.61,0], [.42,.18,.32], colors.gold);
    return items;
}

function shader(gl, type, source) {
    const item = gl.createShader(type);
    gl.shaderSource(item, source);
    gl.compileShader(item);
    if (!gl.getShaderParameter(item, gl.COMPILE_STATUS)) {
        const error = gl.getShaderInfoLog(item);
        gl.deleteShader(item);
        throw new Error(error);
    }
    return item;
}

function createRenderer(canvas) {
    const gl = canvas.getContext("webgl", {alpha: true, antialias: true});
    if (!gl) return null;
    const vertex = shader(gl, gl.VERTEX_SHADER, vertexSource);
    const fragment = shader(gl, gl.FRAGMENT_SHADER, fragmentSource);
    const program = gl.createProgram();
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
        const error = gl.getProgramInfoLog(program);
        gl.deleteProgram(program);
        throw new Error(error);
    }
    gl.useProgram(program);
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(0, 0, 0, 0);
    const mesh = (vertices) => {
        const buffer = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(vertices), gl.STATIC_DRAW);
        return {buffer, count: vertices.length/6};
    };
    const cylinders = cylinderMesh();
    const meshes = {box: mesh(boxMesh()), cylinder: mesh(cylinders)};
    function loadFactory() {
        const coil = cylinderMesh(.48);
        Object.assign(meshes, {
            tower: mesh(towerMesh(cylinders)), stone: mesh(stoneMesh()),
            coil: mesh(coil), bucket: mesh(towerMesh(coil)), gable: mesh(gableMesh()),
            ...Object.fromEntries(Object.entries(factoryFootprints).map(([name, outline]) => [name, mesh(footprintMesh(outline))])),
        });
        return makeFactoryScene();
    }
    const point = gl.getAttribLocation(program, "aPoint");
    const normal = gl.getAttribLocation(program, "aNormal");
    gl.enableVertexAttribArray(point);
    gl.enableVertexAttribArray(normal);
    const uniforms = Object.fromEntries(
        ["Center", "Size", "Eye", "Forward", "Right", "Up", "Spin", "Lens", "Color", "Metal", "Heat", "Water", "Time"]
            .map(name => [name, gl.getUniformLocation(program, "u" + name)]),
    );
    const setVector = (name, value) => gl.uniform3fv(uniforms[name], value);
    let mill, factory;
    const trackMarks = Array.from({length: 15}, () => ({
        shape: "box", center: [0, stripY, 0], size: [.22,.009,1.13], color: colors.motion,
    }));

    return {
        draw(camera, selected, phase, mode, factoryRunning) {
            gl.viewport(0, 0, canvas.width, canvas.height);
            gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
            setVector("Eye", camera.eye);
            setVector("Forward", camera.forward);
            setVector("Right", camera.right);
            setVector("Up", camera.up);
            gl.uniform2f(uniforms.Lens, camera.lens / camera.aspect, camera.lens);
            gl.uniform1f(uniforms.Time, phase);
            let shape;
            function drawMesh(item) {
                if (shape !== item.shape) {
                    shape = item.shape;
                    gl.bindBuffer(gl.ARRAY_BUFFER, meshes[shape].buffer);
                    gl.vertexAttribPointer(point, 3, gl.FLOAT, false, 24, 0);
                    gl.vertexAttribPointer(normal, 3, gl.FLOAT, false, 24, 12);
                }
                setVector("Center", item.center);
                setVector("Size", item.size);
                setVector("Color", item.station === selected ? colors.active : item.color);
                const angle = (item.angle || 0) + (item.speed || 0) * phase;
                gl.uniform2f(uniforms.Spin, Math.cos(angle), Math.sin(angle));
                gl.uniform1f(uniforms.Metal, item.metal ?? (shape === "cylinder" || shape === "coil" ? 1 : 0));
                gl.uniform1f(uniforms.Heat, item.heat || 0);
                gl.uniform1f(uniforms.Water, item.water ? 1 : 0);
                gl.drawArrays(gl.TRIANGLES, 0, meshes[shape].count);
            }
            if (mode === "factory") {
                factory ??= loadFactory();
                for (const item of factory) drawMesh(item);
                const {index, progress} = factoryFrame(phase);
                drawFactoryMaterial(drawMesh, selected, index === selected ? progress : 0, factoryRunning);
                return;
            }
            mill ??= makeScene();
            for (const item of mill) drawMesh(item);
            if (phase > 0) {
                for (let i = 0; i < trackMarks.length; i++) {
                    const item = trackMarks[i];
                    item.center[0] = -8.94 + (phase * 3.2 + i * 1.2) % 17.88;
                    item.center[1] = stripY + .14 - (item.center[0] + 8.94) * .0046;
                    drawMesh(item);
                }
            }
        },
        dispose() {
            Object.values(meshes).forEach(item => gl.deleteBuffer(item.buffer));
            gl.deleteProgram(program);
        },
    };
}

const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
const normalise = v => v.map(n => n / Math.hypot(...v));
const cross = ([ax, ay, az], [bx, by, bz]) => [ay*bz - az*by, az*bx - ax*bz, ax*by - ay*bx];
const dot = (a, b) => a.reduce((sum, n, i) => sum + n*b[i], 0);
const studyPoses = new WeakMap();
const standApproachTime = 680;

function orbit(yaw, pitch, zoom, closer, stop, aspect, mode, anchor) {
    const inFactory = mode === "factory";
    const wide = inFactory ? Math.max(34, 59 / aspect) : Math.max(21, 36 / aspect);
    const distance = (wide + ((inFactory ? 11 : 8) - wide) * closer) / zoom;
    const offset = [Math.sin(yaw)*Math.cos(pitch), Math.sin(pitch), Math.cos(yaw)*Math.cos(pitch)];
    const forward = offset.map(n => -n);
    const right = normalise(cross(forward, [0, 1, 0]));
    const up = cross(right, forward);
    const [x,z,lift=1] = anchor || factoryLocations[stop];
    const target = inFactory ? [mix(-3.5,x,closer),1.05+lift*closer,mix(1.50,z,closer)] : [x,1.60,0];
    return {eye: target.map((n,i) => n + offset[i]*distance), forward, right, up, lens: 2.95, aspect};
}

function pickStation(event, canvas, camera, mode) {
    const rect = canvas.getBoundingClientRect();
    const x = ((event.clientX - rect.left)/rect.width*2 - 1) * camera.aspect / camera.lens;
    const y = (1 - (event.clientY - rect.top)/rect.height*2) / camera.lens;
    const ray = camera.forward.map((n,i) => n + camera.right[i]*x + camera.up[i]*y);
    let selected = null, nearest = Infinity;
    const inFactory = mode === "factory";
    const points = inFactory ? factoryLocations : stopsX.map(x => [x, 0]);
    for (let i = 0; i < points.length; i++) {
        const mill = i > 0 && i < stopsX.length - 1;
        const [x,z] = points[i];
        const halfX = inFactory ? 2.55 : 1.1;
        const halfZ = inFactory ? 2.20 : 1.52;
        const low = [x-halfX, .13, z-halfZ];
        const high = [x+halfX, inFactory ? factoryHeights[i] : mill ? 4.0 : 2.04, z+halfZ];
        let near = 0, far = Infinity;
        for (let axis = 0; axis < 3; axis++) {
            if (Math.abs(ray[axis]) < 1e-8) {
                if (camera.eye[axis] < low[axis] || camera.eye[axis] > high[axis]) far = -1;
                continue;
            }
            const a = (low[axis]-camera.eye[axis])/ray[axis];
            const b = (high[axis]-camera.eye[axis])/ray[axis];
            near = Math.max(near, Math.min(a,b));
            far = Math.min(far, Math.max(a,b));
        }
        if (far >= near && near < nearest) {
            nearest = near;
            selected = i;
        }
    }
    return selected;
}

export default function({parentElement, data, setStateValue}) {
    const canvas = parentElement.querySelector("canvas");
    const detail = name => parentElement.querySelector('[data-detail="' + name + '"]');
    const millStops = parentElement.querySelector(".mill3d-mill-stops");
    const millButtons = [...millStops.querySelectorAll("[data-stop]")];
    const siteStops = parentElement.querySelector(".mill3d-factory-stops");
    const markerLayer = parentElement.querySelector(".mill3d-markers");
    parentElement.querySelector(".mill3d-lesson-controls").hidden = !data.syncStop;
    const controls = [...parentElement.querySelectorAll("[data-action]")];
    const action = name => controls.find(button => button.dataset.action === name);
    const play = action("play");
    const speedButton = action("speed");
    const nextStageButton = action("next-stage");
    const speeds = [1, 2, 4];
    const fallback = parentElement.querySelector(".mill3d-fallback");
    const viewport = parentElement.querySelector(".mill3d-view");
    const routeStatus = parentElement.querySelector("[data-route-status]");
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const handlers = new AbortController();
    const listen = (node, type, fn) => node.addEventListener(type, fn, {signal: handlers.signal});
    const home = () => mode === "factory" ? [-.29, .68] : [-.45, .55];
    let mode = data.route && data.initialView !== "mill" ? "factory" : "mill";
    let yaw, pitch, zoom = 1, closer = 0, selected = data.initialStop, lastFactoryStop = 0;
    let renderer, camera, drag, animation = 0, phase = 0, previous = 0, playing = false, speed = 1;
    let move = null, routeStarted = false, visible = true;
    let millAim = 0, millMove = null;
    const savedPose = data.syncStop && studyPoses.get(parentElement);

    function rememberStudyPose() {
        if (data.syncStop) studyPoses.set(parentElement, {yaw, pitch, zoom, closer, phase, playing, speed, millAim, millMove});
    }

    function siteButtons(container) {
        const result = (data.route || []).map((stop, i) => {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = stop.title;
            listen(button, "click", () => choose(i));
            return button;
        });
        container.replaceChildren(...result);
        return result;
    }
    const factoryButtons = siteButtons(siteStops);
    const markers = siteButtons(markerLayer);
    const places = data.route ? factoryLandmarks.map(({label,point}) => {
        const marker = document.createElement("span");
        marker.className = "mill3d-place";
        marker.textContent = label;
        markerLayer.append(marker);
        return {marker, point};
    }) : [];

    function schedule() {
        if (renderer && !animation && (visible || !playing || move || millMove)) animation = requestAnimationFrame(render);
    }
    function placeMarkers(cam, showLandmarks) {
        const project = (node, world) => {
            const point = world.map((value, axis) => value - cam.eye[axis]);
            const depth = dot(point, cam.forward);
            const px = .5 + dot(point, cam.right) * cam.lens / (2 * cam.aspect * depth);
            const py = .5 - dot(point, cam.up) * cam.lens / (2 * depth);
            node.hidden = depth <= .25 || px < .065 || px > .935 || py < .08 || py > .94;
            node.style.left = 100 * px + "%";
            node.style.top = 100 * py + "%";
        };
        markers.forEach((button, i) => {
            const [x,z] = factoryLocations[i];
            project(button, [x, factoryHeights[i] + .15, z]);
            button.style.zIndex = i === selected ? 2 : 1;
        });
        places.forEach(({marker,point}) => {
            if (showLandmarks) project(marker, point);
            else marker.hidden = true;
        });
    }
    function showRouteStatus(message) {
        if (routeStatus.textContent !== message) routeStatus.textContent = message;
        routeStatus.hidden = !message;
    }
    function render(now) {
        animation = 0;
        if (playing && previous) phase += Math.min((now-previous)/1000, .05) * speed;
        previous = playing ? now : 0;
        if (millMove) {
            const progress = clamp((now - millMove.start) / standApproachTime, 0, 1);
            const t = ease(progress);
            millAim = mix(millMove.fromX, millMove.toX, t);
            closer = mix(millMove.from, 1, t) - 4 * t * (1 - t) * millMove.pullback;
            zoom = mix(millMove.zoom, 1, t);
            if (progress === 1) millMove = null;
        }
        let viewYaw = yaw, viewPitch = pitch, viewZoom = zoom;
        let anchor = mode === "mill" ? [millAim, 0] : undefined;
        let approach = closer;
        if (playing && mode === "factory") {
            const {index, progress} = factoryFrame(phase);
            if (selected !== index) select(index);
            const transfer = index < factoryLocations.length - 1 ? Math.max(0,(progress-.82)/.18) : 0;
            const t = ease(transfer);
            const from = factoryFocus(index);
            const to = factoryFocus(Math.min(index+1,factoryLocations.length-1));
            anchor = from.map((value,i) => mix(value,to[i],t));
            closer = reducedMotion ? 0 : (.73-.21*Math.sin(Math.PI*t)) * ease(Math.min(1,phase/.65));
            approach = closer;
            showRouteStatus(`${index+1} / ${factoryLocations.length} · ${data.route[index].title} · ${factoryAction(index,progress)}`);
            if (phase >= factoryDuration) {
                phase = factoryDuration;
                pause();
                move = {kind: "end", start: now, from: closer, yaw, pitch, zoom};
            }
        }
        if (move?.kind === "end") {
            const elapsed = now - move.start;
            const returnTime = reducedMotion ? 0 : 850;
            const overviewTime = 1450;
            const zoomTime = reducedMotion ? 0 : millApproachTime;
            const [wideYaw,widePitch] = home();
            if (elapsed >= returnTime + overviewTime + zoomTime) {
                changeView("mill");
                return;
            }
            if (elapsed < returnTime + overviewTime) {
                const t = returnTime > 0 ? ease(Math.min(1,elapsed/returnTime)) : 1;
                approach = mix(move.from,0,t);
                viewYaw = mix(move.yaw,wideYaw,t);
                viewPitch = mix(move.pitch,widePitch,t);
                viewZoom = mix(move.zoom,1,t);
                anchor = exhibitOrigin(factoryLocations.length-1);
                showRouteStatus(t === 1 ? "제철소 3D 모형 (교육용)" : "제철소 전경으로 돌아가는 중");
            } else {
                if (selected !== coldStation) select(coldStation);
                approach = ease((elapsed-returnTime-overviewTime)/zoomTime);
                viewYaw = wideYaw;
                viewPitch = widePitch;
                viewZoom = 1;
                anchor = factoryLocations[coldStation];
                showRouteStatus("냉간압연 라인으로 확대 중");
            }
        } else if (move) {
            const progress = clamp((now-move.start)/millApproachTime,0,1);
            if (progress === 1) {
                changeView("mill");
                return;
            }
            approach = mix(move.from,1,ease(progress));
        } else if (mode === "factory" && !playing) {
            anchor = factoryFocus(selected);
        }
        const ratio = Math.min(window.devicePixelRatio || 1, 1.7);
        const width = Math.round(canvas.clientWidth * ratio);
        const height = Math.round(canvas.clientHeight * ratio);
        if (!width || !height) return;
        if (canvas.width !== width || canvas.height !== height) {
            canvas.width = width;
            canvas.height = height;
        }
        camera = orbit(viewYaw, viewPitch, viewZoom, approach, selected, width/height, mode, anchor);
        renderer.draw(camera, selected, phase, mode, playing && mode === "factory");
        if (mode === "factory") placeMarkers(camera, approach <= .20);
        if (playing || move || millMove) schedule();
    }
    function select(stop) {
        selected = stop;
        const inFactory = mode === "factory";
        const info = (inFactory ? data.route : data.stops)[stop];
        if (inFactory) lastFactoryStop = stop;
        const mark = (button, i) => button.setAttribute("aria-pressed", String(i === stop));
        (inFactory ? factoryButtons : millButtons).forEach(mark);
        if (inFactory) markers.forEach(mark);
        detail("title").textContent = info.title;
        setEmphasizedText(detail("note"), info.note);
        const prompt = detail("prompt");
        setEmphasizedText(prompt, info.prompt || "");
        prompt.hidden = !info.prompt;
        const rows = info.metrics.map(([name, value]) => {
            const row = document.createElement("div");
            const term = document.createElement("dt");
            const answer = document.createElement("dd");
            term.textContent = name;
            answer.textContent = value;
            row.append(term, answer);
            return row;
        });
        detail("metrics").replaceChildren(...rows);
        if (inFactory) nextStageButton.disabled = stop >= data.route.length - 1;
        action("previous").disabled = stop === 0;
        action("next").disabled = stop === data.stops.length - 1;
        schedule();
    }
    function choose(stop) {
        const limit = mode === "factory" ? data.route.length : data.stops.length;
        if (move || stop < 0 || stop >= limit) return;
        if (mode === "factory") {
            pause();
            routeStarted = false;
            phase = factoryStartTime(stop);
            showRouteStatus("");
        } else if (renderer && (closer > 0 || millMove || (stop > 0 && stop < limit - 1))) {
            approachStand(stop);
        }
        if (data.syncStop && stop === selected) return;
        select(stop);
        if (data.syncStop) {
            rememberStudyPose();
            setStateValue("stop", stop);
        }
    }
    function changeZoom(factor) {
        millMove = null;
        zoom = clamp(zoom * factor, .72, 2.15);
        schedule();
    }
    function pause() {
        playing = false;
        previous = 0;
        play.textContent = mode === "factory" ? "▶ 공정 순서 재생" : "▶ 공정 재생";
        play.setAttribute("aria-pressed", "false");
    }
    // 재생이 느리다는 의견에 따라 1배 → 2배 → 4배 순서로 바꿉니다.
    function setSpeed(value) {
        speed = speeds.includes(value) ? value : 1;
        const next = speeds[(speeds.indexOf(speed) + 1) % speeds.length];
        speedButton.textContent = `${speed}×`;
        speedButton.setAttribute("aria-label", `재생 속도 ${speed}배, 누르면 ${next}배`);
        speedButton.title = `재생 속도 ${speed}배 (누르면 ${next}배)`;
    }
    // 재생 중에는 다음 공정의 시작으로 건너뛰어 계속 재생하고, 멈춰 있으면 다음 공정을 고릅니다.
    function nextStage() {
        if (mode !== "factory") return;
        const index = playing ? factoryFrame(phase).index : selected;
        const next = index + 1;
        if (next >= data.route.length) return;
        if (!playing) {
            choose(next);
            return;
        }
        phase = factoryStartTime(next);
        select(next);
    }
    function startPlaying() {
        playing = true;
        play.textContent = "Ⅱ 일시정지";
        play.setAttribute("aria-pressed", "true");
    }
    const fullscreenButton = action("fullscreen");
    const fullscreenTarget = parentElement.querySelector(".mill3d");
    function toggleFullscreen() {
        const doc = parentElement.ownerDocument;
        if (doc.fullscreenElement) doc.exitFullscreen?.();
        else fullscreenTarget?.requestFullscreen?.().catch(() => {});
    }
    if (fullscreenButton) {
        if (!fullscreenTarget?.requestFullscreen) fullscreenButton.hidden = true;
        listen(parentElement.ownerDocument, "fullscreenchange", () => {
            const on = parentElement.ownerDocument.fullscreenElement === fullscreenTarget;
            fullscreenButton.textContent = on ? "전체 화면 끝내기" : "⛶ 전체 화면";
            fullscreenButton.setAttribute("aria-pressed", String(on));
            schedule();
        });
    }
    function resetCamera() {
        [yaw, pitch] = home();
        closer = 0;
        zoom = 1;
        millAim = 0;
        millMove = null;
    }
    function approachStand(stop) {
        const toX = stopsX[stop];
        if (millMove?.toX === toX || (!millMove && millAim === toX && closer === 1 && zoom === 1)) return;
        if (reducedMotion) {
            millAim = toX;
            closer = 1;
            zoom = 1;
        } else {
            const pullback = .17 * closer * Math.min(Math.abs(toX - millAim) / 6, 1);
            millMove = {start: performance.now(), fromX: millAim, toX, from: closer, zoom, pullback};
        }
        schedule();
    }
    function focusCamera() {
        if (mode === "mill") {
            approachStand(selected);
            return;
        }
        closer = 1;
        zoom = 1;
        schedule();
    }
    function changeView(next, notify = true) {
        mode = next;
        move = null;
        routeStarted = false;
        showRouteStatus("");
        const inFactory = mode === "factory";
        phase = inFactory ? factoryStartTime(lastFactoryStop) : 0;
        siteStops.hidden = !inFactory;
        millStops.hidden = inFactory;
        action("enter").hidden = !inFactory;
        action("overview").hidden = inFactory || !data.route;
        // '다음 공정'은 제철소 전경의 공정 순서에만 있습니다. 냉간압연 안에서는 '다음 위치' 버튼을 씁니다.
        nextStageButton.hidden = !inFactory;
        viewport.dataset.scene = mode;
        markerLayer.hidden = !inFactory || !renderer;
        pause();
        resetCamera();
        select(inFactory ? lastFactoryStop : data.initialStop);
        if (notify) setStateValue("view", mode);
    }
    function enterMill() {
        if (move || mode !== "factory") return;
        pause();
        select(coldStation);
        phase = factoryStartTime(coldStation);
        if (!renderer || reducedMotion) {
            changeView("mill");
            return;
        }
        showRouteStatus("냉간압연 라인으로 확대 중");
        move = {kind: "manual", start: performance.now(), from: closer};
        schedule();
    }
    function updateAvailability() {
        controls.forEach(button => {
            const type = button.dataset.action;
            if (type === "previous") button.disabled = selected === 0;
            else if (type === "next") button.disabled = selected === data.stops.length - 1;
            else button.disabled = !renderer && !["enter", "overview"].includes(type);
        });
        markerLayer.hidden = mode !== "factory" || !renderer;
        fallback.hidden = Boolean(renderer);
    }
    function init() {
        try {
            renderer = createRenderer(canvas);
        } catch (error) {
            console.warn("ROLL WATCH 3D renderer", error);
            renderer = null;
        }
        updateAvailability();
        schedule();
    }

    changeView(mode, false);
    if (savedPose) {
        ({yaw, pitch, zoom, closer, phase, millAim, millMove} = savedPose);
        setSpeed(savedPose.speed);
        if (savedPose.playing) startPlaying();
    }
    init();
    millButtons.forEach((button, i) => {
        listen(button, "click", () => choose(i));
    });
    controls.forEach(button => listen(button, "click", () => {
        if (move) return;
        switch (button.dataset.action) {
            case "zoom-in": changeZoom(1.20); break;
            case "zoom-out": changeZoom(1/1.20); break;
            // UAT 4차: 공정 순서 재생 중에는 카메라가 재생을 따라가서 전체 보기가 듣지 않았습니다. 재생을 멈추고 돌아갑니다.
            case "reset": if (playing) pause(); resetCamera(); schedule(); break;
            case "fullscreen": toggleFullscreen(); break;
            case "next-stage": nextStage(); break;
            case "speed": setSpeed(speeds[(speeds.indexOf(speed) + 1) % speeds.length]); break;
            case "focus": focusCamera(); break;
            case "previous": choose(selected - 1); break;
            case "next": choose(selected + 1); break;
            case "enter": enterMill(); break;
            case "overview": changeView("factory"); break;
            case "play":
                if (playing) pause();
                else {
                    if (mode === "factory" && !routeStarted) {
                        routeStarted = true;
                        phase = 0;
                        resetCamera();
                        select(0);
                    }
                    startPlaying();
                }
                break;
        }
        schedule();
    }));
    listen(canvas, "pointerdown", event => {
        if (!renderer || move || drag || event.button !== 0) return;
        drag = {id: event.pointerId, x: event.clientX, y: event.clientY, yaw, pitch, moved: false};
        canvas.focus({preventScroll: true});
        canvas.setPointerCapture(event.pointerId);
    });
    listen(canvas, "pointermove", event => {
        if (drag?.id !== event.pointerId) return;
        const dx = event.clientX-drag.x, dy = event.clientY-drag.y;
        drag.moved ||= Math.hypot(dx, dy) > 4;
        if (!drag.moved) return;
        yaw = drag.yaw - dx*.012;
        pitch = clamp(drag.pitch + dy*.009, .13, 1.42);
        schedule();
    });
    listen(canvas, "pointerup", event => {
        if (drag?.id !== event.pointerId) return;
        if (!drag.moved && camera) {
            const picked = pickStation(event, canvas, camera, mode);
            if (picked !== null) choose(picked);
        }
        drag = null;
    });
    listen(canvas, "lostpointercapture", () => { drag = null; });
    listen(canvas, "keydown", event => {
        if (!renderer || move) return;
        switch (event.key) {
            case "ArrowLeft": yaw += .15; break;
            case "ArrowRight": yaw -= .15; break;
            case "ArrowUp": pitch = clamp(pitch+.1, .13, 1.42); break;
            case "ArrowDown": pitch = clamp(pitch-.1, .13, 1.42); break;
            case "+":
            case "=": changeZoom(1.2); break;
            case "-": changeZoom(1/1.2); break;
            default: return;
        }
        event.preventDefault();
        schedule();
    });
    listen(canvas, "webglcontextlost", event => {
        event.preventDefault();
        if (animation) cancelAnimationFrame(animation);
        animation = 0;
        renderer = null;
        move = null;
        millMove = null;
        routeStarted = false;
        showRouteStatus("");
        pause();
        updateAvailability();
    });
    listen(canvas, "webglcontextrestored", init);
    const resize = new ResizeObserver(schedule);
    resize.observe(canvas);
    const visibility = new IntersectionObserver(([entry]) => {
        visible = entry.isIntersecting;
        if (visible) {
            schedule();
        } else if (playing && !move && !millMove) {
            if (animation) cancelAnimationFrame(animation);
            animation = 0;
            previous = 0;
        }
    });
    visibility.observe(canvas);
    return () => {
        rememberStudyPose();
        handlers.abort();
        resize.disconnect();
        visibility.disconnect();
        if (animation) cancelAnimationFrame(animation);
        renderer?.dispose();
    };
}
