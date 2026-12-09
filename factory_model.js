// The process route is arranged for the lesson. The waterfront follows the character of Pohang.
const factoryLocations = [[-9,-3.9], [-3.1,-3.9], [2.8,-3.9], [8.7,-3.9], [8.7,3.6], [2.8,3.6], [-3.1,3.6]];
const factoryHeights = [5.05, 4.55, 3.18, 4.01, 2.69, 3.24, 2.62];
const coldStation = 5;
const [ironX,ironZ] = factoryLocations[0];
const ironChargeRail = {
    bottom: [ironX-3.55,.46,ironZ-.11],
    top: [ironX-1.02,4.88,ironZ-.11],
    hopper: [ironX-.40,4.70,ironZ-.40],
};
const railAngle = Math.atan2(ironChargeRail.top[1]-ironChargeRail.bottom[1],ironChargeRail.top[0]-ironChargeRail.bottom[0]);
const factoryLandmarks = [
    {label: "형산강", point: [-17.6,.16,2.8]},
    {label: "영일만", point: [5.8,.10,12.0]},
    {label: "원료 부두", point: [-4.5,1.22,8.2]},
];
const factoryFootprints = {
    worksBank: [[-15.1,-8], [12.3,-8], [16.6,-4.2], [16.6,4.95], [13.8,7.1], [-11.4,7.1], [-14.72,3.65]],
    cityBank: [[-26,-8.5], [-19.4,-8.5], [-19.6,3.6], [-22.76,7.2], [-26.7,8.2]],
    inlandBank: [[-15.1,-22], [27,-22], [25,-13], [17,-7.2], [-15.1,-7.2]],
    bulkHull: [[-.47,-.5], [.34,-.5], [.5,-.19], [.5,.19], [.34,.5], [-.47,.5], [-.5,.26], [-.5,-.26]],
};

function makeFactoryScene() {
    const scene = [];
    const paving = [.28,.38,.40], asphalt = [.19,.27,.30], wall = [.55,.64,.66];
    const roof = [.23,.47,.62], trim = [.68,.75,.76], dark = [.24,.30,.33];
    const rust = [.57,.30,.17], metal = [.46,.54,.58], catwalk = [.73,.57,.24];
    const bank = [.31,.46,.36], quay = [.47,.52,.51];
    const part = (shape, center, size, color, props={}) => scene.push({shape, center, size, color, ...props});
    const box = (center, size, color, props) => part("box", center, size, color, props);
    const tower = (x,z,y,radius,height,color) => part("tower",[x,y,z],[2*radius,height,2*radius],color);
    const brace = (x1,y1,x2,y2,z,width,color) => box(
        [(x1+x2)/2,(y1+y2)/2,z], [Math.hypot(x2-x1,y2-y1),width,width], color,
        {angle: Math.atan2(y2-y1,x2-x1)},
    );
    const stack = (x,z,height,radius) => {
        tower(x,z,height/2,radius,height,metal);
        tower(x,z,height-.35,radius+.025,.22,trim);
        tower(x,z,height-.10,radius+.03,.20,[.27,.59,.53]);
    };
    const hall = (x,z,width,depth,height,color=wall,top=roof) => {
        box([x,height/2+.07,z],[width,height,depth],color);
        for (const side of [-1,1]) {
            box([x,.27,z+side*(depth/2+.016)],[width+.02,.23,.043],dark);
            box([x,height*.75,z+side*(depth/2+.019)],[width*.88,.15,.045],metal);
        }
        for (const offset of [-.27,0,.27]) {
            box([x+offset*width,.69,z+depth/2+.025],[width*.14,1.20,.050],dark);
        }
        part("gable",[x,height+.22,z],[width+.20,.40,depth+.19],top);
        box([x,height+.44,z],[width*.80,.045,.27],trim);
    };
    const quayCrane = (x,z,toward) => {
        const legs = z-.17;
        box([x,.18,legs],[1.18,.23,1.18],metal);
        for (const side of [-1,1]) {
            box([x+side*.39,1.08,legs],[.16,1.76,.19],catwalk);
            brace(x+side*.39,.39,x-side*.27,1.76,legs+.08,.075,catwalk);
        }
        box([x,1.94,z+toward*.59],[.17,.19,2.16],catwalk);
        box([x,1.73,z+toward*1.50],[.32,.31,.45],rust);
        box([x,1.25,z+toward*1.55],[.025,.69,.025],dark);
    };
    const freighter = (x,z,length,beam) => {
        part("bulkHull",[x,-.08,z],[length,.55,beam],[.27,.34,.37]);
        part("bulkHull",[x,-.23,z],[length*1.01,.19,beam*1.02],[.60,.34,.25]);
        for (const i of [-1,0,1]) {
            box([x+i*length*.21,.25,z],[length*.17,.12,beam*.66],[.20,.27,.29]);
        }
        box([x-length*.39,.46,z],[length*.14,.51,beam*.73],trim);
        box([x-length*.40,.79,z],[length*.10,.22,beam*.53],wall);
        tower(x-length*.43,z,.98,.081,.24,rust);
    };

    // A continuous water surface makes the shape of the river mouth visible as the camera turns.
    box([0,-.40,1],[76,.25,51],[.11,.35,.46],{water:true});
    part("worksBank",[0,-.235,0],[1,.48,1],quay);
    part("cityBank",[0,-.26,0],[1,.43,1],bank);
    part("inlandBank",[0,-.24,0],[1,.43,1],[.33,.45,.36]);
    for (const [x,z,w,h] of [[-10.5,-11.9,6.2,1.53],[-6.4,-12.7,7.1,1.70],[.3,-15,7.9,1.90],
                             [10.2,-12.8,6.4,1.52],[16,-11.8,7.8,1.34]]) {
        part("stone",[x,.26,z],[w,h,3.92],[.29,.46,.35]);
    }
    box([4.7,.01,-8.98],[24.1,.08,.47],asphalt);
    box([-3.75,.06,7.39],[14.4,.18,.78],quay);
    box([10.25,.06,7.40],[11.2,.17,.64],quay);
    box([3.9,.022,6.47],[23.4,.062,.66],asphalt);
    for (const z of [-6.55,.07,6.24]) {
        box([-.20,.026,z],[25.0,.050,.49],asphalt);
        for (let x=-12; x<12; x+=1.15) box([x,.056,z],[.56,.018,.025],trim);
    }
    for (const x of [-12.2,14.0]) box([x,.03,-.10],[.39,.065,10.6],asphalt);

    // The opposite bank stays lower, visibly across the river from the works.
    for (const [i,x] of [-24.9,-23.45,-22.05,-20.63].entries()) {
        for (const [j,z] of [-5.9,-4.4,-2.8,-1.15, .45,2.1].entries()) {
            const height = .38 + ((i*3+j*2)%5)*.11;
            const color = (j+i)%3 === 0 ? [.53,.46,.42] : [.55,.61,.60];
            box([x,height/2,z],[.73,height,.73],color);
            box([x,height+.035,z],[.78,.07,.77],j%2 ? [.39,.46,.55] : [.42,.47,.46]);
        }
    }
    box([-17.36,.34,-4.37],[5.2,.22,.88],paving);
    for (const z of [-4.76,-3.98]) box([-17.36,.67,z],[5.2,.12,.07],trim);
    for (const x of [-18.58,-16.12]) box([x,-.09,-4.37],[.27,.84,.51],metal);
    for (const [x,z,r,h] of [[-25.8,5.8,1.8,.79],[-24.4,6.1,1.34,.6],[-23.3,5.2,1.02,.66]]) {
        part("stone",[x,.16,z],[r,h,r*.90],[.24,.48,.33]);
    }

    // Bulk handling on the quay connects the harbor, ore yard and blast-furnace side.
    freighter(-4.8,9.3,7.48,1.43);
    freighter(9.3,9.1,5.52,1.08);
    for (const x of [-7.4,-3.95,8.2,11.1]) quayCrane(x,7.3,1);
    for (const [i,color] of [[.58,.29,.18],[.21,.25,.28],[.68,.63,.49]].entries()) {
        const x = -10.46 + i*1.36;
        box([x,.13,5.58],[1.27,.17,1.27],asphalt);
        for (const [dx,dz] of [[-.26,-.19],[.21,-.11],[.04,.20]]) {
            part("stone",[x+dx,.28,5.64+dz],[.74,.47,.72],color,{angle:i*.29+dz});
        }
    }
    box([-10.95,.74,1.83],[.32,.23,6.0],catwalk);
    for (const z of [-.32,1.55,3.45]) box([-10.95,.38,z],[.16,.73,.17],metal);

    // Tall twin chimneys inside a light steel frame echo the riverside Pohang silhouette.
    for (const [x,z] of [[-13.25,1.57],[-12.78,1.53]]) stack(x,z,6.28,.14);
    for (const z of [1.22,1.86]) {
        for (const x of [-13.54,-12.51]) box([x,2.72,z],[.10,5.39,.10],trim);
        for (let y=.45; y<5; y+=.87) {
            box([-13.02,y,z],[1.08,.075,.070],trim);
            brace(-13.52,y,-12.53,y+.81,z,.055,trim);
            brace(-12.53,y,-13.52,y+.81,z,.055,trim);
        }
    }
    box([-13.02,5.31,1.54],[1.17,.09,.74],trim);

    for (const x of [-5.4,1.2,7.6]) hall(x,-6.46,4.20,1.03,1.38,[.50,.58,.61],[.20,.39,.55]);
    for (let i=0; i<factoryLocations.length; i++) {
        const [x,z] = factoryLocations[i];
        box([x,.045,z],[5.23,.085,4.72],paving);
        box([x,.107,z+2.20],[4.24,.045,.095],colors.guide,{station:i});
        if (i < factoryLocations.length-1) {
            const [nx,nz] = factoryLocations[i+1];
            box([(x+nx)/2,.113,(z+nz)/2],[Math.abs(nx-x)+.13,.026,Math.abs(nz-z)+.13],catwalk);
        }
    }
    let [x,z] = factoryLocations[0];
    hall(x-1.25,z+.56,1.40,1.99,1.47,[.50,.58,.61]);
    for (const dx of [-.40,1.15]) {
        const height = dx < 0 ? 4.44 : 3.84;
        tower(x+dx,z-.41,1.23,.72,2.29,rust);
        tower(x+dx,z-.41,2.50,.63,.58,trim);
        tower(x+dx,z-.41,(2.72+height)/2,.47,height-2.72,metal);
        tower(x+dx,z-.41,height,.36,.21,dark);
        box([x+dx,2.23,z-.41],[1.81,.13,1.42],catwalk);
        stack(x+dx+.63,z-1.38,height+.29,.16);
    }
    box([x+.38,3.17,z-1.04],[2.24,.20,.25],catwalk);

    const [startX,startY,railZ] = ironChargeRail.bottom;
    const [topX,topY] = ironChargeRail.top;
    const [hopperX,hopperY,hopperZ] = ironChargeRail.hopper;
    for (const offset of [-.32,.32]) {
        brace(startX,startY,topX,topY,railZ+offset,.083,trim);
        brace(startX,startY-.24,topX,topY-.24,railZ+offset,.12,metal);
    }
    for (let rung=0; rung<=12; rung++) {
        const t = rung/12;
        box([mix(startX,topX,t),mix(startY,topY,t)-.09,railZ],
            [.113,.095,.79],catwalk,{angle:railAngle});
    }
    for (const t of [.22,.52,.79]) {
        const railX = mix(startX,topX,t), railY = mix(startY,topY,t);
        for (const offset of [-.34,.34]) {
            box([railX,(railY-.20)/2,railZ+offset],[.11,railY-.20,.11],metal);
        }
        box([railX,railY-.23,railZ],[.23,.11,.88],metal);
    }
    part("bucket",[hopperX,hopperY,hopperZ],[1.08,.41,1.03],dark);
    part("bucket",[hopperX,hopperY+.20,hopperZ],[1.12,.11,1.08],catwalk);
    box([startX-.66,.18,railZ],[1.0,.34,1.13],metal);
    for (const [offset,color] of [[-.35,[.64,.29,.14]],[0,[.19,.21,.24]],[.35,[.78,.75,.58]]]) {
        part("stone",[startX-.66,.48,railZ+offset],[.37,.36,.34],color);
    }

    [x,z] = factoryLocations[1];
    hall(x,z+.08,4.61,2.83,2.48,[.55,.59,.60]);
    stack(x-1.51,z-.80,4.22,.21);
    stack(x+1.14,z-.75,4.53,.24);
    box([x,.84,z+1.59],[1.49,.14,.17],catwalk);
    [x,z] = factoryLocations[2];
    hall(x-.58,z,2.87,2.53,2.31);
    hall(x+1.41,z+.11,1.45,2.04,1.54);
    box([x+1.79,.35,z+.44],[1.10,.15,1.04],rust);
    [x,z] = factoryLocations[3];
    hall(x,z-.09,5.02,2.88,2.54,[.57,.62,.63],[.27,.47,.59]);
    stack(x-1.83,z-.67,3.94,.23);
    box([x+1.13,.74,z+1.58],[1.25,.17,.49],rust);
    [x,z] = factoryLocations[4];
    hall(x+.62,z-.47,2.48,2.39,1.62,[.39,.58,.58],[.26,.50,.58]);
    for (const dx of [-1.54,-.60,.36]) {
        box([x+dx,.46,z+.73],[.78,.65,1.47],paving);
        box([x+dx,.82,z+.73],[.69,.052,1.31],[.31,.59,.55]);
    }
    stack(x-1.45,z-1.15,2.54,.14);
    [x,z] = factoryLocations[coldStation];
    hall(x,z-.22,5.22,2.81,2.67,[.49,.66,.71],[.17,.46,.64]);
    box([x,1.60,z+1.29],[1.92,.18,.22],colors.active);
    box([x,.22,z+1.63],[1.70,.20,.70],trim);
    [x,z] = factoryLocations[6];
    hall(x+.50,z-.19,3.49,2.68,2.05,[.47,.58,.64],[.22,.41,.59]);
    hall(x-1.58,z+.10,1.11,1.91,1.27);
    for (const dx of [-.89,-.34,.21,.76]) tower(x+dx,z+1.49,.45,.20,.61,colors.steel);
    return scene;
}

const factoryStepTime = 3.8;
const ironStepTime = 6.8;
const factoryStartTime = stage => stage === 0 ? 0 : ironStepTime + (stage-1)*factoryStepTime;
const factoryDuration = factoryStartTime(factoryLocations.length);
const millApproachTime = 1050;

const factoryMaterial = {
    ore: [.65,.27,.13], coke: [.18,.20,.23], limestone: [.82,.79,.64],
    scrap: [.55,.65,.71], moltenIron: [1,.33,.055], moltenSteel: [1,.63,.16],
    hotSlab: [.92,.29,.10], scaled: [.33,.27,.25], pickled: [.57,.71,.72],
    cold: [.61,.76,.85], finish: [.75,.86,.90], liquor: [.25,.68,.65],
    shell: [.25,.34,.39], refractory: [.59,.38,.26], rail: [.33,.48,.55],
};

const mix = (start, end, t) => start + (end - start) * t;
const ease = t => t * t * (3 - 2 * t);
const chargeFlow = {start:.08, top:.44, fall:.12, spacing:.052, batches:4};
const chargeComplete = chargeFlow.top + chargeFlow.fall + chargeFlow.spacing*(chargeFlow.batches-1);
const processDirection = stage => stage >= 4 ? -1 : 1;
function factoryFrame(phase) {
    const index = phase < ironStepTime ? 0 : Math.min(
        1 + Math.floor((phase-ironStepTime)/factoryStepTime), factoryLocations.length-1,
    );
    const length = index === 0 ? ironStepTime : factoryStepTime;
    return {index, progress: Math.min(1,(phase-factoryStartTime(index))/length)};
}
function factoryAction(index, progress) {
    if (progress > .82 && index < factoryLocations.length-1) return "다음 공정으로 이동";
    if (index === 0) {
        if (progress < chargeFlow.start) return "원료 투입 대기";
        if (progress < chargeFlow.top) return "원료 레일 상승";
        if (progress < chargeComplete) return "고로 상부 투입";
        return "용선 산출";
    }
    return progress < .25 ? "투입" : progress < .66 ? "가공" : "산출";
}

function exhibitOrigin(stage) {
    const [x,z] = factoryLocations[stage];
    return [x, z + 2.13];
}

function factoryFocus(stage) {
    return stage === 0 ? [ironX-1.55,ironZ+.42,2.35] : [...exhibitOrigin(stage),1];
}

function drawIronCharge(draw, progress) {
    const {bottom,top,hopper} = ironChargeRail;
    const materials = [factoryMaterial.ore,factoryMaterial.coke,factoryMaterial.limestone];
    const {start,top:arrival,fall:fallTime,spacing,batches} = chargeFlow;
    for (let batch=0; batch<batches; batch++) {
        const time = progress-batch*spacing;
        if (time < 0 || time >= arrival+fallTime) continue;
        const travel = ease(Math.max(0,Math.min(1,(time-start)/(arrival-start))));
        const fall = Math.max(0,(time-arrival)/fallTime);
        for (const [lane,color] of materials.entries()) {
            const offset = (lane-1)*.185;
            const onRail = [
                mix(bottom[0],top[0],travel), mix(bottom[1],top[1],travel)+.12, top[2]+offset,
            ];
            const center = [
                mix(onRail[0],hopper[0]+offset*.43,fall),
                mix(onRail[1],hopper[1]+.13,fall*fall)+.16*Math.sin(Math.PI*fall),
                mix(onRail[2],hopper[2]+offset*.54,fall),
            ];
            const size = .20+((batch+lane)%3)*.032;
            draw({shape:"stone",center,size:[size,size*.88,size],color,angle:lane*.94+batch*.63+fall*1.25});
        }
    }
}

function drawFactoryMaterial(draw, stage, progress, moving) {
    const m = factoryMaterial;
    const [originX,originZ] = exhibitOrigin(stage);
    const direction = processDirection(stage);
    const port = 1.43;
    const work = Math.min(1, progress / .82);
    const finish = work >= .78;
    const animation = ease(Math.min(1, work * 1.18));
    const emit = (shape, x, y, z, size, color, options={}) => draw({
        shape, center: [originX+direction*x, y, originZ+z], size, color, ...options,
        angle: direction*(options.angle || 0), speed: direction*(options.speed || 0),
    });
    const box = (x,y,z,l,h,w,color,options) => emit("box",x,y,z,[l,h,w],color,options);
    const coil = (x,y,z,size,color) => emit("coil",x,y,z,[size,size,.66],color);
    const vessel = (x,y,z,color,hot=0) => {
        emit("bucket",x,y,z,[.76,.62,.69],m.refractory);
        emit("tower",x,y+.23,z,[.34,.06,.34],color,{heat: hot});
        box(x,y-.28,z,.91,.12,.85,m.shell);
    };
    const slab = (x,y,z,length,thickness,color,heat=0) =>
        box(x,y,z,length,thickness,.68,color,{heat});
    const rollers = (x,y,z,width=.95) => {
        for (const offset of [-.43,.43]) box(x,y-.26,z+offset,.17,.81,.12,m.rail);
        for (const offset of [-.16,.16]) emit("cylinder",x,y+offset,z,[.23,.23,width],m.shell,{speed: offset*22});
    };
    const rocks = (x,y,z,color,group,option={}) => {
        for (let i=0; i<5; i++) {
            const size = .15 + ((i+group)%3)*.064;
            const shift = (i%3-1)*.19;
            emit("stone",x+shift,y+size*.28+(i>2?.10:0),z+(i%2-.5)*.23,
                [size,size*.83,size*.92],color,{...option,angle: (i+group)*.82});
        }
    };
    function output(kind,x,y,z) {
        switch (kind) {
            case 0: vessel(x,y+.22,z,m.moltenIron,.8); break;
            case 1: vessel(x,y+.22,z,m.moltenSteel,.9); break;
            case 2: slab(x,y,z,1.38,.24,m.hotSlab,.58); break;
            case 3: coil(x,y+.34,z,.81,m.scaled); break;
            case 4: coil(x,y+.34,z,.82,m.pickled); break;
            case 5: coil(x,y+.35,z,.73,m.cold); break;
            case 6: coil(x,y+.35,z,.79,m.finish); break;
        }
    }

    // An open working platform keeps each process visible beside its building.
    box(0,.25,0,4.65,.20,1.36,m.shell);
    box(0,.36,.64,4.59,.065,.032,m.rail);
    const transfer = moving && progress >= .82 && stage < factoryLocations.length - 1;
    if (transfer) {
        const [nextX,nextZ] = exhibitOrigin(stage+1);
        const nextInlet = nextX - processDirection(stage+1)*port;
        const localDestination = direction*(nextInlet-originX);
        const t = ease((progress-.82)/.18);
        output(stage,mix(port,localDestination,t),.48 + .24*Math.sin(Math.PI*t),mix(0,nextZ-originZ,t));
    } else if (finish && (stage !== 0 || progress >= chargeComplete)) {
        output(stage,port,.49,0);
    }

    switch (stage) {
        case 0:
            drawIronCharge(draw, progress);
            if (progress >= chargeComplete && !transfer) {
                box(1.30,.64,-.39,.17,.08,.56,m.moltenIron,{heat:.9});
            }
            break;
        case 1: {
            vessel(mix(-1.68,-.65,animation),.69+animation*.20,-.20,m.moltenIron,.75);
            for (let i=0; i<3; i++) {
                box(mix(-1.43,-.42,animation)+i*.16,.54+i*.07,.32,.14,.17,.17,m.scrap,{angle:i*.6});
            }
            rocks(mix(-1.02,-.49,animation),.54,-.32,m.limestone,3);
            emit("bucket",.29,1.02,0,[.90,1.04,.92],m.refractory);
            box(.29,1.79,0,.10,.64,.10,m.rail);
            if (work > .24 && work < .86) {
                box(.29,1.29,0,.06,.34,.06,[.46,.81,1],{heat:.45});
                emit("tower",.29,1.18,0,[.39,.09,.37],m.moltenSteel,{heat:.86});
            }
            break;
        }
        case 2: {
            vessel(-.95,1.63,0,m.moltenSteel,.85);
            box(-.66,1.29,0,.58,.24,.65,m.rail);
            if (work > .12) box(-.47,1.27,0,.105,.66,.10,m.moltenSteel,{heat:.92});
            for (const z of [-.39,.39]) box(-.38,.90,z,.64,.62,.12,m.rail);
            for (let i=0; i<4; i++) emit("cylinder",-.25+i*.47,.47,0,[.13,.13,.87],m.rail,{speed:3});
            if (!finish) slab(mix(-.46,.97,animation),.66,0,mix(.28,1.28,animation),.24,m.hotSlab,.58);
            break;
        }
        case 3: {
            box(-1.53,.98,0,.91,1.19,1.04,m.refractory);
            box(-1.06,.66,0,.046,.35,.59,m.hotSlab,{heat:.65});
            rollers(-.28,.78,0);
            rollers(.43,.71,0);
            if (!transfer) slab(mix(-1.16,.78,animation),.66,0,mix(.92,2.19,animation),
                mix(.25,.06,animation),m.hotSlab,mix(.87,.23,animation));
            if (!finish) coil(1.48,.76,0,.49 + animation*.19,m.scaled);
            break;
        }
        case 4: {
            coil(-1.62,.81,0,.80,m.scaled);
            for (const x of [-.69,.05,.77]) {
                box(x,.48,0,.65,.21,1.03,m.rail);
                box(x,.59,0,.61,.052,.93,m.liquor);
                for (const z of [-.49,.49]) box(x,.67,z,.65,.24,.055,m.rail);
            }
            if (!transfer) {
                slab(-.91,.74,0,1.16,.049,m.scaled);
                slab(mix(-.10,.81,animation),.74,0,mix(.32,1.17,animation),.048,m.pickled);
                for (let i=0;i<3;i++) emit("tower",.12+i*.23,.80,0,[.08,.03,.08],m.liquor);
            }
            if (!finish) coil(1.62,.78,0,.44+animation*.21,m.pickled);
            break;
        }
        case 5: {
            coil(-1.60,.81,0,.82,m.pickled);
            for (const x of [-.69,-.30,.08,.46,.84]) rollers(x,.74,0,.84);
            if (!transfer) {
                slab(-.95,.75,0,1.18,.085,m.pickled);
                slab(mix(.10,1.10,animation),.74,0,mix(.39,1.50,animation),.035,m.cold);
            }
            if (!finish) coil(1.65,.76,0,.42+animation*.19,m.cold);
            break;
        }
        case 6: {
            coil(-1.60,.81,0,.74,m.cold);
            box(-.72,.94,0,.81,1.04,.94,m.shell);
            box(-.30,.73,0,.06,.28,.53,m.moltenIron,{heat:.68});
            rollers(.02,.75,0);
            box(.68,.49,0,.55,.25,1.02,m.rail);
            box(.68,.63,0,.50,.052,.88,[.53,.64,.67],{metal:1});
            slab(mix(-.75,1.01,animation),.72,0,mix(.81,1.75,animation),.04,m.finish);
            if (!finish) coil(1.62,.77,0,.45+animation*.18,m.finish);
            break;
        }
    }
}
