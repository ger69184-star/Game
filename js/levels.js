import { LEVEL_DEFS } from './data.js';

export function createLevel(THREE, index) {
  const config = LEVEL_DEFS[index];
  const root = new THREE.Group();
  root.name = `world-${index + 1}`;
  const colliders = [];
  const cameraObstacles = [];
  const pickups = [];
  const checkpoints = [];
  const breakables = [];
  const movers = [];
  const disappearing = [];
  const animated = [];
  const slowZones = [];
  const hazards = [];
  const poundButtons = [];
  const enemySpawns = [];
  const particles = [];
  let bossKey = null;
  let cage = null;

  const mat = (color, extra = {}) => new THREE.MeshStandardMaterial({
    color,
    roughness: 0.86,
    flatShading: true,
    ...extra,
  });
  const boxGeo = new THREE.BoxGeometry(1, 1, 1);
  const sphereGeo = new THREE.SphereGeometry(1, 10, 7);
  const smallSphereGeo = new THREE.SphereGeometry(1, 8, 6);

  function addMesh(geometry, material, position, scale = [1, 1, 1], parent = root, options = {}) {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(position[0], position[1], position[2]);
    mesh.scale.set(scale[0], scale[1], scale[2]);
    mesh.castShadow = options.castShadow ?? true;
    mesh.receiveShadow = options.receiveShadow ?? true;
    if (options.name) mesh.name = options.name;
    if (options.rotation) mesh.rotation.set(options.rotation[0], options.rotation[1], options.rotation[2]);
    parent.add(mesh);
    return mesh;
  }

  function makeCollider(x, bottom, z, width, height, depth, options = {}) {
    const collider = {
      minX: x - width / 2,
      maxX: x + width / 2,
      minY: bottom,
      maxY: bottom + height,
      minZ: z - depth / 2,
      maxZ: z + depth / 2,
      width,
      height,
      depth,
      enabled: true,
      delta: new THREE.Vector3(),
      bounce: options.bounce || 0,
      conveyor: options.conveyor ? new THREE.Vector3(options.conveyor[0], options.conveyor[1] || 0, options.conveyor[2]) : null,
      name: options.name || 'platform',
      mesh: options.mesh || null,
    };
    colliders.push(collider);
    return collider;
  }

  function addBox(x, bottom, z, width, height, depth, material, options = {}) {
    const mesh = addMesh(boxGeo, material, [x, bottom + height / 2, z], [width, height, depth], root, { name: options.name || 'platform' });
    let collider = null;
    if (options.solid !== false) {
      collider = makeCollider(x, bottom, z, width, height, depth, { ...options, mesh });
      if (options.cameraBlock !== false) cameraObstacles.push(mesh);
    }
    if (options.motion && collider) {
      movers.push({ mesh, collider, motion: options.motion, base: mesh.position.clone(), phase: options.motion.phase || 0 });
    }
    if (options.vanish && collider) {
      disappearing.push({ mesh, collider, ...options.vanish, phase: options.vanish.phase || 0, wasActive: true });
    }
    if (options.conveyorStripe) {
      const stripeMat = mat(options.conveyorStripe, { roughness: 0.48, metalness: 0.12 });
      const stripeGroup = new THREE.Group();
      stripeGroup.position.set(x, bottom + height + 0.012, z);
      root.add(stripeGroup);
      const amount = Math.max(2, Math.floor(depth / 1.15));
      for (let i = 0; i < amount; i += 1) {
        const stripe = addMesh(new THREE.BoxGeometry(width * 0.76, 0.018, 0.07), stripeMat, [0, 0, (i / amount) * depth - depth / 2], [1, 1, 1], stripeGroup, { castShadow: false, receiveShadow: false });
        stripe.userData.offset = (i / amount) * depth;
      }
      animated.push({ type: 'conveyor', group: stripeGroup, depth, width, speed: options.stripeSpeed || 1.8 });
    }
    return { mesh, collider };
  }

  function addPlane(width, depth, color, x, y, z, options = {}) {
    const material = mat(color, { transparent: Boolean(options.opacity && options.opacity < 1), opacity: options.opacity ?? 1, roughness: options.roughness ?? 0.7, side: THREE.DoubleSide, emissive: options.emissive || '#000000', emissiveIntensity: options.emissiveIntensity || 0 });
    const mesh = addMesh(new THREE.PlaneGeometry(width, depth), material, [x, y, z], [1, 1, 1], root, { castShadow: false, receiveShadow: false, name: options.name });
    mesh.rotation.x = -Math.PI / 2;
    if (options.rotationY) mesh.rotation.y = options.rotationY;
    return mesh;
  }

  function addCylinder(x, bottom, z, radiusTop, radiusBottom, height, material, options = {}) {
    const geometry = new THREE.CylinderGeometry(radiusTop, radiusBottom, height, options.radialSegments || 9, 1);
    const mesh = addMesh(geometry, material, [x, bottom + height / 2, z], [1, 1, 1], root, { name: options.name || '' });
    if (options.rotation) mesh.rotation.set(options.rotation[0], options.rotation[1], options.rotation[2]);
    return mesh;
  }

  function addTree(x, z, theme = 'forest', scale = 1) {
    const group = new THREE.Group();
    group.position.set(x, 0, z);
    group.scale.setScalar(scale);
    root.add(group);
    if (theme === 'forest') {
      const trunk = addMesh(new THREE.CylinderGeometry(0.22, 0.32, 1.5, 7), mat('#745139'), [0, 0.73, 0], [1, 1, 1], group);
      trunk.rotation.z = (x % 3) * 0.025;
      addMesh(new THREE.ConeGeometry(1.05, 1.55, 7), mat('#357d52'), [0, 1.75, 0], [1, 1, 1], group);
      addMesh(new THREE.ConeGeometry(0.8, 1.3, 7), mat('#4a9657'), [0, 2.45, 0], [1, 1, 1], group);
      addMesh(new THREE.ConeGeometry(0.53, 1.0, 7), mat('#72aa5c'), [0, 3.03, 0], [1, 1, 1], group);
    } else if (theme === 'palm') {
      const trunk = addMesh(new THREE.CylinderGeometry(0.18, 0.31, 3.4, 7), mat('#9c6b40'), [0, 1.6, 0], [1, 1, 1], group);
      trunk.rotation.z = 0.1;
      const crown = new THREE.Group();
      crown.position.set(0.12, 3.25, 0);
      group.add(crown);
      const leafMat = mat('#5c9957');
      for (let i = 0; i < 7; i += 1) {
        const a = (i / 7) * Math.PI * 2;
        const leaf = addMesh(new THREE.ConeGeometry(0.34, 2.15, 5), leafMat, [Math.cos(a) * 0.76, 0, Math.sin(a) * 0.76], [1, 1, 1], crown);
        leaf.rotation.z = -Math.cos(a) * 0.82;
        leaf.rotation.x = Math.sin(a) * 0.82;
        leaf.rotation.y = a;
      }
      addMesh(sphereGeo, mat('#8ed06d'), [0, 3.18, 0], [0.29, 0.31, 0.29], group);
    } else if (theme === 'factory') {
      addMesh(new THREE.CylinderGeometry(0.26, 0.36, 2.9, 8), mat('#53616a'), [0, 1.38, 0], [1, 1, 1], group);
      addMesh(new THREE.CylinderGeometry(0.36, 0.3, 0.22, 8), mat('#a56b43'), [0, 2.82, 0], [1, 1, 1], group);
      addMesh(new THREE.SphereGeometry(0.52, 8, 6), mat('#626b6c'), [0, 3.26, 0], [1, 1.5, 1], group);
      addMesh(new THREE.SphereGeometry(0.57, 8, 6), new THREE.MeshStandardMaterial({ color: '#e2a354', emissive: '#bd4d1b', emissiveIntensity: 0.55, roughness: 0.5 }), [0, 3.12, 0], [1, 0.19, 1], group, { castShadow: false });
    }
    return group;
  }

  function addRock(x, y, z, scale, color = '#718167') {
    const rock = addMesh(new THREE.DodecahedronGeometry(1, 0), mat(color), [x, y, z], [scale[0], scale[1], scale[2]], root);
    rock.rotation.set(x * 0.07, z * 0.11, x * 0.04);
    return rock;
  }

  function addMushroom(x, z, capColor = '#e46b57', scale = 1) {
    const group = new THREE.Group();
    group.position.set(x, 0, z);
    group.scale.setScalar(scale);
    root.add(group);
    addMesh(new THREE.CylinderGeometry(0.23, 0.34, 1.12, 9), mat('#f1d9a6'), [0, 0.56, 0], [1, 1, 1], group);
    const cap = addMesh(new THREE.SphereGeometry(0.78, 10, 7), mat(capColor), [0, 1.27, 0], [1.08, 0.48, 1.08], group);
    cap.castShadow = true;
    const spotMat = mat('#fff1d0');
    const spots = [[-0.38, 1.49, 0.15], [0.33, 1.48, 0.3], [0, 1.57, -0.38], [0.46, 1.4, -0.25], [-0.52, 1.4, -0.24]];
    for (const p of spots) addMesh(smallSphereGeo, spotMat, p, [0.12, 0.075, 0.11], group, { castShadow: false });
    const collider = makeCollider(x, 1.24 * scale, z, 1.18 * scale, 0.13 * scale, 1.18 * scale, { bounce: 12.2, name: 'mushroom trampoline' });
    collider.minY = 1.24 * scale;
    collider.maxY = 1.37 * scale;
    return { group, collider };
  }

  function addPickup(type, x, y, z, options = {}) {
    const group = new THREE.Group();
    group.position.set(x, y, z);
    root.add(group);
    let light = null;
    if (type === 'coin') {
      const gold = new THREE.MeshStandardMaterial({ color: '#ffd45e', metalness: 0.42, roughness: 0.3, emissive: '#a96c13', emissiveIntensity: 0.34 });
      const edge = new THREE.MeshStandardMaterial({ color: '#c47b21', metalness: 0.48, roughness: 0.35 });
      const coin = addMesh(new THREE.TorusGeometry(0.24, 0.075, 6, 12), gold, [0, 0, 0], [1, 1, 1], group, { castShadow: false });
      coin.rotation.x = 0.2;
      addMesh(new THREE.CylinderGeometry(0.115, 0.115, 0.055, 10), edge, [0, 0, 0], [1, 1, 1], group, { rotation: [Math.PI / 2, 0, 0], castShadow: false });
      light = new THREE.PointLight('#ffd45e', 0.7, 3.2, 2);
      light.position.set(0, 0.1, 0);
      group.add(light);
    } else {
      const gold = new THREE.MeshStandardMaterial({ color: '#ffe28a', metalness: 0.58, roughness: 0.24, emissive: '#e69525', emissiveIntensity: 0.8 });
      const shaft = addMesh(new THREE.CylinderGeometry(0.055, 0.065, 0.54, 8), gold, [0, 0.12, 0], [1, 1, 1], group, { castShadow: false });
      addMesh(new THREE.TorusGeometry(0.22, 0.058, 7, 14), gold, [0, 0.43, 0], [1, 1, 1], group, { castShadow: false });
      addMesh(new THREE.BoxGeometry(0.2, 0.055, 0.09), gold, [0.13, -0.08, 0], [1, 1, 1], group, { castShadow: false });
      addMesh(new THREE.BoxGeometry(0.065, 0.18, 0.09), gold, [0.205, -0.18, 0], [1, 1, 1], group, { castShadow: false });
      const jewel = addMesh(new THREE.OctahedronGeometry(0.11, 0), new THREE.MeshStandardMaterial({ color: '#91f0d0', emissive: '#3db99a', emissiveIntensity: 0.65, metalness: 0.25, roughness: 0.24 }), [0, 0.48, 0], [1, 1, 1], group, { castShadow: false });
      jewel.rotation.z = Math.PI / 4;
      light = new THREE.PointLight('#f9cf68', 1.05, 4.8, 2);
      light.position.set(0, 0.5, 0);
      group.add(light);
    }
    const pickup = {
      type,
      group,
      position: new THREE.Vector3(x, y, z),
      baseY: y,
      active: options.active !== false,
      collected: false,
      requiredBoss: Boolean(options.requiredBoss),
      id: options.id || `${type}-${pickups.length + 1}`,
      light,
    };
    if (!pickup.active) group.visible = false;
    pickups.push(pickup);
    if (type === 'key' && options.requiredBoss) bossKey = pickup;
    return pickup;
  }

  function addCoinsLine(start, end, count, yStart = 0.92, yEnd = yStart) {
    for (let i = 0; i < count; i += 1) {
      const t = count === 1 ? 0 : i / (count - 1);
      const x = THREE.MathUtils.lerp(start[0], end[0], t);
      const z = THREE.MathUtils.lerp(start[1], end[1], t);
      const y = THREE.MathUtils.lerp(yStart, yEnd, t) + (i % 2 === 0 ? 0.05 : 0);
      addPickup('coin', x, y, z);
    }
  }

  function addCheckpoint(x, z, label) {
    const group = new THREE.Group();
    group.position.set(x, 0, z);
    root.add(group);
    const poleMat = mat('#c9c6a5', { metalness: 0.16, roughness: 0.55 });
    addMesh(new THREE.CylinderGeometry(0.055, 0.065, 2.25, 7), poleMat, [0, 1.12, 0], [1, 1, 1], group);
    const flagMat = new THREE.MeshStandardMaterial({ color: '#e85f55', roughness: 0.75, side: THREE.DoubleSide, emissive: '#641d19', emissiveIntensity: 0.18 });
    const flagGeo = new THREE.BufferGeometry();
    flagGeo.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 0.7, -0.12, 0, 0, -0.47, 0], 3));
    flagGeo.computeVertexNormals();
    const flag = new THREE.Mesh(flagGeo, flagMat);
    flag.position.set(0.035, 2.18, 0);
    flag.castShadow = true;
    group.add(flag);
    const base = addMesh(new THREE.CylinderGeometry(0.32, 0.38, 0.18, 9), mat('#746d50'), [0, 0.09, 0], [1, 1, 1], group);
    const pointLight = new THREE.PointLight('#ff695b', 0.65, 4.2, 2);
    pointLight.position.set(0, 1.65, 0);
    group.add(pointLight);
    const checkpoint = { group, x, z, label, active: false, flagMat, pointLight, base };
    checkpoints.push(checkpoint);
    return checkpoint;
  }

  function makeCage(x, z) {
    const group = new THREE.Group();
    group.position.set(x, 0, z);
    root.add(group);
    addMesh(new THREE.BoxGeometry(2.15, 0.24, 1.9), mat('#6d6251'), [0, 0.13, 0], [1, 1, 1], group);
    addMesh(new THREE.BoxGeometry(2.28, 0.1, 2.03), mat('#b68b4d', { metalness: 0.2 }), [0, 0.29, 0], [1, 1, 1], group);
    const barMat = mat('#88959a', { metalness: 0.64, roughness: 0.35 });
    for (const side of [-1, 1]) {
      addMesh(new THREE.BoxGeometry(0.11, 2.05, 0.11), barMat, [side * 1.04, 1.34, -0.88], [1, 1, 1], group);
      addMesh(new THREE.BoxGeometry(0.11, 2.05, 0.11), barMat, [side * 1.04, 1.34, 0.88], [1, 1, 1], group);
      addMesh(new THREE.BoxGeometry(0.1, 2.05, 0.1), barMat, [side * 0.68, 1.34, -0.88], [1, 1, 1], group);
      addMesh(new THREE.BoxGeometry(0.1, 2.05, 0.1), barMat, [side * 0.34, 1.34, -0.88], [1, 1, 1], group);
      addMesh(new THREE.BoxGeometry(0.1, 2.05, 0.1), barMat, [side * 0.68, 1.34, 0.88], [1, 1, 1], group);
      addMesh(new THREE.BoxGeometry(0.1, 2.05, 0.1), barMat, [side * 0.34, 1.34, 0.88], [1, 1, 1], group);
    }
    addMesh(new THREE.BoxGeometry(2.1, 0.12, 0.1), barMat, [0, 2.35, -0.88], [1, 1, 1], group);
    addMesh(new THREE.BoxGeometry(2.1, 0.12, 0.1), barMat, [0, 2.35, 0.88], [1, 1, 1], group);
    const door = new THREE.Group();
    door.position.set(-1.04, 0, 0.88);
    group.add(door);
    addMesh(new THREE.BoxGeometry(0.1, 2.05, 0.1), barMat, [0, 1.34, 0], [1, 1, 1], door);
    addMesh(new THREE.BoxGeometry(0.1, 2.05, 0.1), barMat, [0.34, 1.34, 0], [1, 1, 1], door);
    addMesh(new THREE.BoxGeometry(0.1, 2.05, 0.1), barMat, [0.68, 1.34, 0], [1, 1, 1], door);
    addMesh(new THREE.BoxGeometry(0.76, 0.12, 0.1), barMat, [0.34, 2.35, 0], [1, 1, 1], door);
    const friend = new THREE.Group();
    friend.position.set(0, 0.34, -0.08);
    group.add(friend);
    const friendFur = mat('#d8a95b');
    addMesh(sphereGeo, friendFur, [0, 0.69, 0], [0.35, 0.38, 0.32], friend);
    addMesh(sphereGeo, friendFur, [0, 1.21, 0.02], [0.31, 0.3, 0.27], friend);
    addMesh(sphereGeo, friendFur, [-0.22, 1.42, 0], [0.1, 0.12, 0.1], friend);
    addMesh(sphereGeo, friendFur, [0.22, 1.42, 0], [0.1, 0.12, 0.1], friend);
    addMesh(sphereGeo, mat('#fff5d9'), [-0.11, 1.23, 0.25], [0.04, 0.05, 0.025], friend);
    addMesh(sphereGeo, mat('#fff5d9'), [0.11, 1.23, 0.25], [0.04, 0.05, 0.025], friend);
    addMesh(sphereGeo, mat('#27221b'), [0, 1.18, 0.31], [0.05, 0.04, 0.035], friend);
    const cageLight = new THREE.PointLight('#f2c66b', 0.55, 5, 2);
    cageLight.position.set(0, 1.6, 0);
    group.add(cageLight);
    return { group, door, friend, cageLight, x, z, opened: false, openProgress: 0 };
  }

  function makeCrate(x, z) {
    const bodyMat = mat('#a8663f');
    const trimMat = mat('#e1aa63');
    const result = addBox(x, 0, z, 1.05, 1.0, 1.05, bodyMat, { name: 'breakable honey crate' });
    const decoration = new THREE.Group();
    decoration.position.set(x, 0, z);
    root.add(decoration);
    addMesh(new THREE.BoxGeometry(1.08, 0.13, 0.13), trimMat, [0, 0.5, 0], [1, 1, 1], decoration);
    addMesh(new THREE.BoxGeometry(0.13, 1.08, 0.13), trimMat, [0, 0.5, 0], [1, 1, 1], decoration);
    addMesh(new THREE.BoxGeometry(0.13, 1.08, 0.13), trimMat, [0, 0.5, 0], [1, 1, 1], decoration, { rotation: [0, 0, Math.PI / 2] });
    const crate = { mesh: result.mesh, collider: result.collider, decoration, x, z, broken: false };
    breakables.push(crate);
    return crate;
  }

  function makePalmOasis(x, z) {
    const water = addPlane(11, 8, '#42b9bd', x, 0.045, z, { opacity: 0.88, roughness: 0.27, emissive: '#0e6974', emissiveIntensity: 0.32 });
    water.material.metalness = 0.06;
    animated.push({ type: 'water', mesh: water, baseY: 0.045, phase: x * 0.13 });
    addRock(x - 4, 0.22, z - 2.8, [1.2, 0.32, 0.7], '#a9874f');
    addRock(x + 4.1, 0.18, z + 2.7, [1.0, 0.28, 0.65], '#aa8750');
    addTree(x - 5, z - 3, 'palm', 0.9);
    addTree(x + 5.4, z - 1.8, 'palm', 1.03);
    addTree(x + 3.8, z + 3.8, 'palm', 0.76);
    for (let i = 0; i < 4; i += 1) {
      addMesh(smallSphereGeo, mat('#e8b955'), [x - 3.3 + i * 0.37, 0.19, z - 2.15 + (i % 2) * 0.23], [0.12, 0.12, 0.12], root);
    }
  }

  function makeLaser(x1, z1, x2, z2, y, color = '#ff5a68') {
    const dx = x2 - x1;
    const dz = z2 - z1;
    const length = Math.hypot(dx, dz);
    const beamMaterial = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 1.7, roughness: 0.25, transparent: true, opacity: 0.86 });
    const beam = addMesh(new THREE.BoxGeometry(length, 0.09, 0.09), beamMaterial, [(x1 + x2) / 2, y, (z1 + z2) / 2], [1, 1, 1], root, { castShadow: false });
    beam.rotation.y = -Math.atan2(dz, dx);
    for (const [x, z] of [[x1, z1], [x2, z2]]) {
      addCylinder(x, 0, z, 0.15, 0.18, y + 0.25, mat('#454e55', { metalness: 0.55 }), { radialSegments: 8 });
      addMesh(sphereGeo, new THREE.MeshStandardMaterial({ color: '#ffb474', emissive: '#ff542e', emissiveIntensity: 1.1 }), [x, y, z], [0.14, 0.14, 0.14], root);
    }
    const hazard = { type: 'laser', x: (x1 + x2) / 2, z: (z1 + z2) / 2, x1, z1, x2, z2, radius: 0.62, y, damageCooldown: 0, active: true, mesh: beam };
    hazards.push(hazard);
    return hazard;
  }

  function addPoundButton(x, z, label, effect = null) {
    const group = new THREE.Group();
    group.position.set(x, 0, z);
    root.add(group);
    const baseMaterial = mat('#4a5046', { metalness: 0.45, roughness: 0.5 });
    const buttonMaterial = new THREE.MeshStandardMaterial({ color: '#e6774e', emissive: '#8a2b18', emissiveIntensity: 0.38, metalness: 0.2, roughness: 0.42 });
    addMesh(new THREE.CylinderGeometry(0.92, 1.0, 0.25, 10), baseMaterial, [0, 0.125, 0], [1, 1, 1], group);
    const top = addMesh(new THREE.CylinderGeometry(0.67, 0.74, 0.3, 10), buttonMaterial, [0, 0.39, 0], [1, 1, 1], group);
    const ring = addMesh(new THREE.TorusGeometry(0.8, 0.055, 5, 14), mat('#f4c56e', { metalness: 0.28 }), [0, 0.25, 0], [1, 1, 1], group);
    ring.rotation.x = Math.PI / 2;
    const light = new THREE.PointLight('#ff9872', 0.65, 4.2, 2);
    light.position.set(0, 0.75, 0);
    group.add(light);
    const button = { x, z, label, effect, group, top, ring, light, pressed: false };
    poundButtons.push(button);
    animated.push({ type: 'poundButton', button });
    return button;
  }

  function pressButtonNear(position) {
    let nearestButton = null;
    let nearestDistance = Infinity;
    for (const button of poundButtons) {
      if (button.pressed) continue;
      const distance = Math.hypot(position.x - button.x, position.z - button.z);
      if (distance < 2.15 && distance < nearestDistance) {
        nearestButton = button;
        nearestDistance = distance;
      }
    }
    if (!nearestButton) return null;
    nearestButton.pressed = true;
    nearestButton.top.position.y = 0.27;
    nearestButton.top.material.color.set('#83df8e');
    nearestButton.top.material.emissive.set('#248b45');
    nearestButton.top.material.emissiveIntensity = 0.75;
    nearestButton.light.color.set('#87ff9e');
    nearestButton.light.intensity = 1.2;
    if (nearestButton.effect === 'disable-laser') {
      const laser = hazards.find((hazard) => hazard.type === 'laser' && hazard.active);
      if (laser) {
        laser.active = false;
        laser.mesh.visible = false;
      }
    }
    return nearestButton;
  }

  function spawnBonusCoin(x, y, z) {
    return addPickup('coin', x, Math.max(0.85, y + 0.6), z, { id: `bonus-${pickups.length + 1}` });
  }

  function addBreakable(x, z) {
    return makeCrate(x, z);
  }

  function addForestWorld() {
    const grass = mat('#66b75d');
    const grassAlt = mat('#71c66a');
    const dirt = mat('#775c42');
    const stone = mat('#858d79');
    const river = mat('#4fb8d0', { emissive: '#125f78', emissiveIntensity: 0.25, roughness: 0.24, metalness: 0.05, transparent: true, opacity: 0.91 });
    addBox(0, -1.15, 13.3, 44, 1.15, 18.2, grass, { name: 'north meadow' });
    addBox(0, -1.15, -11.05, 44, 1.15, 18.1, grass, { name: 'south meadow' });
    addBox(-21.9, -0.35, 1.1, 0.45, 0.35, 6.2, dirt, { cameraBlock: false });
    addBox(21.9, -0.35, 1.1, 0.45, 0.35, 6.2, dirt, { cameraBlock: false });
    const water = addMesh(new THREE.BoxGeometry(44, 0.18, 7.3), river, [0, -0.35, 1.1], [1, 1, 1], root, { castShadow: false, receiveShadow: false, name: 'sunny river' });
    animated.push({ type: 'waterBox', mesh: water, baseY: -0.35 });
    const rippleMat = new THREE.MeshBasicMaterial({ color: '#b7edf0', transparent: true, opacity: 0.29 });
    for (let i = 0; i < 8; i += 1) {
      const ripple = addMesh(new THREE.BoxGeometry(1.5 + (i % 3) * 0.5, 0.018, 0.12), rippleMat, [-19 + i * 5.25, -0.22, -1.5 + (i % 4) * 1.65], [1, 1, 1], root, { castShadow: false });
      animated.push({ type: 'ripple', mesh: ripple, phase: i * 0.71 });
    }
    for (let i = 0; i < 6; i += 1) {
      const plank = addBox(0, 0.02, -2.25 + i * 1.08, 4.1, 0.18, 0.86, mat(i % 2 ? '#9a6d43' : '#a97a4b'), { name: 'wooden bridge plank' });
      plank.mesh.rotation.y = (i % 2 ? -1 : 1) * 0.018;
      addMesh(new THREE.BoxGeometry(4.25, 0.09, 0.12), mat('#604a32'), [0, 0.16, -2.25 + i * 1.08 - 0.33], [1, 1, 1], root);
      addMesh(new THREE.BoxGeometry(4.25, 0.09, 0.12), mat('#604a32'), [0, 0.16, -2.25 + i * 1.08 + 0.33], [1, 1, 1], root);
    }
    addBox(-12, -0.45, 10, 4.2, 0.45, 5.0, dirt, { cameraBlock: false });
    addBox(-12, -0.45, -10.5, 5.2, 0.45, 4.3, dirt, { cameraBlock: false });

    const towerStone = mat('#807f72');
    const towerTrim = mat('#a69d82');
    addBox(-13.2, 0, 6.6, 6.1, 0.55, 5.2, towerStone, { name: 'ancient tower base' });
    addBox(-13.2, 0.55, 6.6, 4.7, 0.58, 4.0, towerTrim, { name: 'tower lower ledge' });
    addBox(-13.2, 1.13, 6.6, 3.45, 0.58, 2.75, towerStone, { name: 'tower upper ledge' });
    addBox(-13.2, 1.71, 6.6, 2.2, 0.62, 1.65, towerTrim, { name: 'tower crown' });
    addBox(-8.5, 0, 10.7, 3.15, 0.58, 3.0, towerStone, { name: 'parkour block one' });
    addBox(-10.2, 0.58, 9.3, 2.7, 0.58, 2.7, towerTrim, { name: 'parkour block two' });
    addBox(-12.1, 1.16, 7.7, 2.6, 0.58, 2.6, towerStone, { name: 'parkour block three' });
    addBox(-14.8, 1.74, 6.2, 2.45, 0.58, 2.35, towerTrim, { name: 'parkour block four' });
    addBox(-15.6, 2.32, 4.1, 2.3, 0.38, 2.1, mat('#938d76'), { name: 'swaying tower lift', motion: { axis: 'z', amplitude: 1.05, speed: 0.78, phase: 1.2 } });
    addBox(-12.7, 3.12, 3.35, 3.05, 0.55, 2.75, towerStone, { name: 'tower summit' });
    // A short stone stair wraps the tower; the moving lift provides an alternate route.
    addBox(-16.9, 0, 11.2, 2.4, 0.42, 2.1, towerStone);
    addBox(-16.0, 0.42, 9.1, 2.15, 0.42, 1.9, towerTrim);
    addBox(-16.2, 0.84, 7.1, 1.85, 0.42, 1.65, towerStone);
    addPickup('key', -12.7, 3.86, 3.35, { id: 'valley-tower-key' });
    const liftBeacon = addMesh(new THREE.OctahedronGeometry(0.22, 0), new THREE.MeshStandardMaterial({ color: '#9de3ff', emissive: '#45aeff', emissiveIntensity: 0.75 }), [-15.6, 3.0, 4.1], [1, 1, 1], root);
    animated.push({ type: 'beacon', mesh: liftBeacon, phase: 0.4 });

    // A translucent waterfall hides a small treasure nook at the south bank.
    const caveRock = mat('#5d675f');
    addBox(21.0, 0, -12.0, 3.2, 3.5, 1.25, caveRock, { name: 'waterfall cave left pillar' });
    addBox(21.0, 0, -6.8, 3.2, 3.5, 1.25, caveRock, { name: 'waterfall cave right pillar' });
    addBox(21.0, 3.4, -9.4, 3.2, 1.9, 5.0, mat('#687164'), { name: 'waterfall cave lintel' });
    const waterfall = addMesh(new THREE.PlaneGeometry(3.15, 4.8, 1, 8), new THREE.MeshStandardMaterial({ color: '#65d9e4', emissive: '#1a8dba', emissiveIntensity: 0.36, transparent: true, opacity: 0.67, side: THREE.DoubleSide, roughness: 0.22 }), [18.92, 2.47, -9.4], [1, 1, 1], root, { castShadow: false, receiveShadow: false });
    waterfall.rotation.y = Math.PI / 2;
    animated.push({ type: 'waterfall', mesh: waterfall, phase: 0.8 });
    addMesh(new THREE.TorusGeometry(1.8, 0.25, 6, 10), mat('#6a7160'), [19.02, 0.4, -9.3], [1, 0.72, 1], root, { rotation: [Math.PI / 2, 0, 0] });
    addPickup('key', 20.2, 1.18, -9.3, { id: 'valley-waterfall-key' });

    addMushroom(5.2, 10.1, '#e96857', 1);
    addMushroom(6.8, 7.2, '#e4a74b', 0.82);
    addMushroom(-5.2, 4.4, '#dc6655', 0.78);
    addMushroom(10.4, 12.9, '#da665a', 0.92);
    for (const [x, z, s] of [[-20, 18, 1.12], [-17, 10, .83], [18, 17, 1.1], [16, 10, .9], [13, 18, .78], [-20, -12, 1], [-16, -17, .8], [15, -16, 1.05], [-20, -5, .75], [20, 1, .82]]) addTree(x, z, 'forest', s);
    for (const [x, z, s] of [[-4, 18, .8], [8, 17, .65], [6, -13, .65], [-6, -14, .7], [14, 3, .55]]) addRock(x, 0.25, z, [s, s * 0.58, s * 0.8], '#708c62');
    for (const [x, z] of [[-3.5, 11.5], [3.7, 15.1], [-5, 8.2]]) addBreakable(x, z);
    addCheckpoint(0, 5.8, 'Мост Дружбы');
    addPoundButton(5.6, 5.8, 'Речной маяк');
    cage = makeCage(0, -15.0);
    enemySpawns.push({ type: 'bee', x: 5, z: 13, range: 3.2, speed: 1.55 });
    enemySpawns.push({ type: 'slime', x: -4.2, z: 8.2, range: 2.5, speed: 0.85 });
    enemySpawns.push({ type: 'boss', bossKind: 'bee', x: 0, z: 8.5, range: 3.6, speed: 1.05, name: 'Большая Робо-пчела', hp: 3 });
    addCoinsLine([0, 15], [0, 8.3], 10, 0.92, 1.05);
    addCoinsLine([-2, 13.6], [-12.1, 7.2], 10, 0.92, 1.15);
    addCoinsLine([0, 4.8], [0, -2.0], 4, 0.9, 0.94);
    addCoinsLine([0, -4.2], [14, -9.0], 6, 0.95, 1.0);
    addPickup('key', 0, 1.15, 8.5, { id: 'valley-boss-key', active: false, requiredBoss: true });
    return { spawn: new THREE.Vector3(0, 0, 16), cage, keyHint: 'Поднимись на башню, загляни за водопад и одолей большую робо-пчелу.' };
  }

  function addDesertWorld() {
    const sand = mat('#d8b66e');
    const sandLight = mat('#eccb7d');
    const pyramid = mat('#c18b4c');
    const pyramidLight = mat('#d6a15c');
    const ground = addBox(0, -1, 0, 46, 1, 48, sand, { name: 'desert floor' });
    ground.mesh.receiveShadow = true;
    // Broad stepped pyramid, built as nested primitive tiers.
    addBox(0, 0, -4.2, 14.8, 0.8, 12.2, pyramid, { name: 'pyramid first tier' });
    addBox(0, 0.8, -4.2, 12.0, 0.72, 9.4, pyramidLight, { name: 'pyramid second tier' });
    addBox(0, 1.52, -4.2, 9.2, 0.72, 6.8, pyramid, { name: 'pyramid third tier' });
    addBox(0, 2.24, -4.2, 6.5, 0.72, 4.65, pyramidLight, { name: 'pyramid fourth tier' });
    addBox(0, 2.96, -4.2, 4.2, 0.72, 2.85, pyramid, { name: 'pyramid summit' });
    addBox(0, 3.68, -4.2, 2.5, 0.42, 1.6, mat('#e1b267'), { name: 'pyramid crown' });
    for (const side of [-1, 1]) {
      addBox(side * 4.8, 0.1, 1.55, 0.14, 0.05, 5.9, mat('#f3d28b'), { solid: false, cameraBlock: false });
    }
    // Rotating warning beams over the stair route.
    for (const [x, z, len, phase] of [[-1.6, 1.05, 8.0, 0], [1.55, -0.65, 6.2, 1.5]]) {
      const pivot = new THREE.Group();
      pivot.position.set(x, 1.35, z);
      root.add(pivot);
      addMesh(new THREE.BoxGeometry(len, 0.13, 0.2), mat('#754f36'), [0, 0, 0], [1, 1, 1], pivot);
      addMesh(new THREE.BoxGeometry(len * 0.92, 0.045, 0.22), mat('#f0c55f'), [0, 0.08, 0], [1, 1, 1], pivot);
      addMesh(new THREE.SphereGeometry(0.17, 8, 6), mat('#72523d'), [len / 2, 0, 0], [1, 1, 1], pivot);
      animated.push({ type: 'rotatingBeam', group: pivot, phase });
    }
    addPickup('key', 0, 4.7, -4.2, { id: 'desert-pyramid-key' });

    // A small walkable maze tucked against the pyramid's eastern base.
    const mazeWall = mat('#9d713f');
    const mazeX = 11.2;
    const mazeZ = -7.5;
    const wall = (x, z, w, d) => addBox(x, 0, z, w, 1.85, d, mazeWall, { name: 'pyramid maze wall' });
    wall(mazeX, mazeZ - 4.2, 8.8, 0.42);
    wall(mazeX, mazeZ + 4.2, 8.8, 0.42);
    wall(mazeX + 4.2, mazeZ, 0.42, 8.8);
    wall(mazeX - 4.2, mazeZ - 1.6, 0.42, 5.6);
    wall(mazeX - 1.2, mazeZ + 0.6, 0.42, 6.8);
    wall(mazeX + 1.4, mazeZ - 1.1, 0.42, 5.2);
    wall(mazeX + 2.7, mazeZ + 1.7, 3.0, 0.42);
    addMesh(new THREE.BoxGeometry(5.4, 0.1, 0.14), mat('#e1b767'), [mazeX, 1.88, mazeZ - 4.2], [1, 1, 1], root);
    addPickup('key', mazeX + 2.6, 0.95, mazeZ + 3.0, { id: 'desert-maze-key' });

    // Oasis and trampoline route to three floating sandstone islands.
    makePalmOasis(14, 8.3);
    addMushroom(7.9, 5.0, '#d87849', 0.95);
    addBox(10.5, 1.78, 4.4, 3.35, 0.42, 3.0, mat('#b18855'), { name: 'oasis floating island one' });
    addBox(14.2, 3.22, 1.55, 3.0, 0.42, 2.75, mat('#b99158'), { name: 'oasis floating island two' });
    addBox(10.8, 4.65, -1.15, 3.35, 0.42, 3.0, mat('#d0a767'), { name: 'oasis floating island three' });
    addBox(10.8, 4.9, -1.15, 2.3, 0.12, 2.1, sandLight, { cameraBlock: false, solid: false });
    addPickup('key', 10.8, 5.55, -1.15, { id: 'desert-oasis-key' });
    // Disappearing stepping stones: their timing is visible in the glow.
    for (const [i, point] of [[0, [4.2, 0.22, 1.1]], [1, [6.4, 0.48, -0.5]], [2, [8.3, 0.8, 1.15]]]) {
      const vanishMat = mat(i % 2 ? '#e6c17a' : '#c5a467', { emissive: '#6a4a1e', emissiveIntensity: 0.16 });
      addBox(point[0], point[1], point[2], 1.8, 0.38, 1.75, vanishMat, { name: 'vanishing sand block', vanish: { period: 4.2, activeFor: 2.8, phase: i * 1.15 } });
    }

    // Wind-shaped low dunes and scattered stone fragments.
    for (const [x, z, scale] of [[-17, 12, 1], [-16, 6, .78], [18, -13, .9], [-19, -11, .82], [18, 14, .72], [-9, -18, .7]]) {
      addMesh(new THREE.SphereGeometry(1, 9, 6), mat('#e4c77e'), [x, 0.22, z], [3.7 * scale, 0.58 * scale, 2.15 * scale], root, { castShadow: false });
    }
    for (const [x, z] of [[-6, 10], [5, 12], [18, 1], [-14, -15]]) addRock(x, 0.22, z, [0.7, 0.32, 0.55], '#b2925e');
    // Quicksand slows movement; rings mark each safe-to-cross patch.
    for (const [x, z, radius] of [[-12.8, 7.1, 3.8], [4.2, 11.2, 3.0], [-7.2, -14, 2.6]]) {
      addPlane(radius * 2, radius * 1.6, '#c59a58', x, 0.02, z, { opacity: 0.73, roughness: 0.94 });
      const ring = addMesh(new THREE.TorusGeometry(radius * 0.83, 0.06, 5, 16), mat('#edce8e', { transparent: true, opacity: 0.58 }), [x, 0.055, z], [1, 1, 1], root, { castShadow: false });
      ring.rotation.x = Math.PI / 2;
      slowZones.push({ x, z, radius, multiplier: 0.42 });
    }
    for (let i = 0; i < 6; i += 1) {
      const dune = addMesh(new THREE.DodecahedronGeometry(1, 0), mat(i % 2 ? '#d9bb79' : '#e2c982'), [-20 + i * 7.8, 0.15, -21], [2.5, 0.45, 1.25], root, { castShadow: false });
      dune.rotation.y = i * 0.24;
    }
    addCheckpoint(0, 12, 'Оазисный привал');
    addPoundButton(-12.4, 11.0, 'Кнопка оазиса');
    cage = makeCage(0, -19.4);
    enemySpawns.push({ type: 'slime', x: -5.8, z: 11, range: 3.2, speed: 0.95 });
    enemySpawns.push({ type: 'bee', x: 8.1, z: -2.5, range: 2.7, speed: 1.45 });
    enemySpawns.push({ type: 'boss', bossKind: 'scorpion', x: -0.8, z: -14.2, range: 3.4, speed: 0.9, name: 'Песчаный страж', hp: 2 });
    for (const [x, z] of [[-3.8, 13.3], [4.1, 15.7], [-8.3, -17.2], [4.3, -18.1]]) addBreakable(x, z);
    addCoinsLine([0, 16], [0, 6.6], 10, 0.9, 1.02);
    addCoinsLine([1.4, 4.7], [10.3, -6.8], 10, 1.02, 1.0);
    const islandCoins = [
      [8.0, 1.15, 5.0], [9.4, 2.85, 4.5], [10.5, 3.0, 4.4], [11.5, 3.0, 4.3],
      [12.4, 3.6, 3.4], [13.2, 4.25, 1.55], [14.1, 4.25, 1.5], [13.4, 4.65, 0.6],
      [11.7, 5.55, -0.9], [10.8, 5.8, -1.15],
    ];
    islandCoins.forEach(([x, y, z]) => addPickup('coin', x, y, z));
    return { spawn: new THREE.Vector3(0, 0, 17), cage, keyHint: 'Пройди по уступам пирамиды, найди лабиринт и используй батут у оазиса.' };
  }

  function addCloudWorld() {
    const cloudStone = mat('#90aeb7');
    const cloudLight = mat('#b9d2d5');
    const cloudMist = new THREE.MeshStandardMaterial({ color: '#f6fcf0', roughness: 1, transparent: true, opacity: 0.72 });
    addBox(0, -0.8, 14, 25, 0.8, 14, mat('#719c86'), { name: 'cloud harbour' });
    addBox(0, 0.65, 7.7, 7.2, 0.42, 5.3, cloudStone, { name: 'first drifting island' });
    addBox(-4.5, 1.28, 1.7, 5.4, 0.42, 5.2, cloudLight, { name: 'west wind platform' });
    addBox(0, 2.02, -4.2, 6.5, 0.45, 5.8, cloudStone, { name: 'high cloud bridge' });
    addBox(0, 0.72, -9.0, 7.1, 0.48, 4.1, cloudLight, { name: 'descending sky bridge' });
    addBox(0, -0.7, -17.0, 17, 0.7, 12.5, mat('#719c86'), { name: 'sky guardian arena' });

    // A staircase winds around a floating watchtower to the first key.
    addBox(4.4, 0, 6.0, 3.0, 0.58, 2.8, cloudStone, { name: 'watchtower step one' });
    addBox(6.2, 0.58, 3.9, 2.8, 0.58, 2.6, cloudLight, { name: 'watchtower step two' });
    addBox(8.1, 1.16, 1.6, 2.65, 0.58, 2.5, cloudStone, { name: 'watchtower step three' });
    addBox(9.8, 1.74, -0.7, 2.6, 0.58, 2.5, cloudLight, { name: 'watchtower step four' });
    addBox(10.0, 2.32, -3.1, 3.6, 0.62, 3.5, mat('#c4d6cf'), { name: 'watchtower crown' });
    addBox(10.0, 2.94, -3.1, 0.35, 3.5, 0.35, cloudStone, { name: 'watchtower spire' });
    addPickup('key', 10.0, 3.83, -3.1, { id: 'cloud-watchtower-key' });
    addBox(-7.5, 0.65, -2.2, 4.2, 0.4, 3.8, cloudLight, { name: 'west island stepping stone' });
    addBox(-11.6, 0.25, -5.8, 4.4, 0.4, 4.2, cloudStone, { name: 'hidden cloud grotto island' });
    addBox(-14.8, -0.15, -9.2, 7.4, 0.5, 7.2, mat('#6f8992'), { name: 'waterfall grotto' });
    const cloudfall = addMesh(new THREE.PlaneGeometry(4.2, 4.6, 1, 8), new THREE.MeshStandardMaterial({ color: '#89dced', emissive: '#397bc0', emissiveIntensity: 0.42, transparent: true, opacity: 0.62, side: THREE.DoubleSide }), [-10.75, 2.25, -9.1], [1, 1, 1], root, { castShadow: false, receiveShadow: false });
    cloudfall.rotation.y = Math.PI / 2;
    animated.push({ type: 'waterfall', mesh: cloudfall, phase: 1.4 });
    addBox(-13.0, 2.7, -9.2, 0.8, 0.65, 5.0, cloudStone, { name: 'grotto stone arch' });
    addBox(-16.6, 2.7, -9.2, 0.8, 0.65, 5.0, cloudStone, { name: 'grotto stone arch' });
    addPickup('key', -14.7, 1.08, -9.2, { id: 'cloud-waterfall-key' });

    for (const [x, y, z, scale] of [[-15, 0.3, 13, 1.0], [16, 0.4, 10, 0.85], [-9, 0.2, 17, 0.7], [13, 1.2, 4, 0.9], [7, 0.4, -14, 1.1], [-8, 0.5, -17, 1.0], [15, 0.6, -20, 0.9]]) {
      const cluster = new THREE.Group();
      cluster.position.set(x, y, z);
      root.add(cluster);
      for (let i = 0; i < 4; i += 1) {
        addMesh(new THREE.SphereGeometry(1, 8, 6), cloudMist, [(i - 1.5) * 0.7 * scale, (i % 2) * 0.25, Math.sin(i * 1.7) * 0.35], [1.0 * scale, 0.55 * scale, 0.72 * scale], cluster, { castShadow: false });
      }
      animated.push({ type: 'cloud', mesh: cluster, baseX: x, phase: x * 0.17 });
    }
    for (const [x, z, scale] of [[-2.4, 8.7, 0.85], [3.4, 4.9, 0.75], [6.5, -8, 0.9]]) addMushroom(x, z, '#e88874', scale);
    const mistPlane = addPlane(38, 14, '#d8eff0', 0, -0.28, -1, { opacity: 0.26, roughness: 1 });
    animated.push({ type: 'water', mesh: mistPlane, baseY: -0.28, phase: 0.9 });
    addCheckpoint(0, 10.3, 'Облачная пристань');
    addPoundButton(-7.3, 11.1, 'Ветровой колокол');
    cage = makeCage(0, -20.0);
    enemySpawns.push({ type: 'bee', x: 4.1, z: 5.2, range: 2.8, speed: 1.6 });
    enemySpawns.push({ type: 'slime', x: -5.0, z: -2.0, range: 1.8, speed: 0.8 });
    enemySpawns.push({ type: 'boss', bossKind: 'bee', x: 0, z: -15.1, range: 3.0, speed: 1.0, name: 'Небесный часовой', hp: 3 });
    addPickup('key', 0, 1.15, -15.1, { id: 'cloud-guardian-key', active: false, requiredBoss: true });
    for (const [x, z] of [[-5.2, 13.5], [5.2, 13.8], [-12.0, 12.4], [5.4, -18.0]]) addBreakable(x, z);
    addCoinsLine([0, 17], [0, 7.7], 10, 0.94, 1.95);
    addCoinsLine([3.1, 8.2], [10, -2.8], 10, 1.0, 4.05);
    addCoinsLine([-8.0, -2.2], [-14.4, -9.1], 4, 1.4, 1.0);
    addCoinsLine([0, -10.0], [0, -17.4], 6, 2.0, 1.1);
    slowZones.push({ x: 0, z: -1.0, radius: 3.4, multiplier: 1.08 });
    return { spawn: new THREE.Vector3(0, 0, 16), cage, keyHint: 'Поднимись к маяку, проверь грот за водопадом и оглуши Небесного часового.' };
  }

  function addIceWorld() {
    const snow = mat('#d5edf0', { roughness: 0.66 });
    const ice = mat('#79b8cd', { roughness: 0.27, metalness: 0.12, emissive: '#1d6077', emissiveIntensity: 0.12 });
    const deepIce = mat('#4b829e', { roughness: 0.29, metalness: 0.16 });
    addBox(0, -0.85, 13.0, 32, 0.85, 18, snow, { name: 'frozen landing' });
    addBox(0, -0.75, -4.7, 36, 0.75, 19.5, snow, { name: 'ice shelf' });
    addBox(0, -0.8, -18.7, 23, 0.8, 13.5, deepIce, { name: 'ice fortress arena' });
    const frozenLake = addPlane(15, 10, '#86d5e8', 0, 0.055, -4.0, { opacity: 0.7, roughness: 0.2, emissive: '#246d88', emissiveIntensity: 0.22 });
    frozenLake.material.metalness = 0.1;
    animated.push({ type: 'water', mesh: frozenLake, baseY: 0.055, phase: 0.4 });
    // Ice tower key: alternating ledges make the climb readable and forgiving.
    addBox(4.3, 0, 4.6, 3.0, 0.58, 2.8, ice, { name: 'crystal climb one' });
    addBox(6.2, 0.58, 2.2, 2.8, 0.58, 2.6, deepIce, { name: 'crystal climb two' });
    addBox(8.1, 1.16, -0.2, 2.8, 0.58, 2.6, ice, { name: 'crystal climb three' });
    addBox(9.7, 1.74, -2.6, 2.6, 0.58, 2.5, deepIce, { name: 'crystal climb four' });
    addBox(9.7, 2.32, -4.8, 4.2, 0.62, 3.6, mat('#a8d6df'), { name: 'crystal tower summit' });
    addPickup('key', 9.7, 3.82, -4.8, { id: 'ice-tower-key' });

    // A narrow crystal cave and a short ice maze hide the second key.
    const caveX = -13.0;
    const caveZ = -8.2;
    addBox(caveX, -0.25, caveZ, 9.0, 0.25, 8.5, deepIce, { name: 'blue crystal grotto floor' });
    const wallMat = mat('#5389a3', { metalness: 0.1, roughness: 0.48 });
    addBox(caveX, 0, caveZ - 4.0, 8.0, 1.75, 0.35, wallMat, { name: 'ice maze wall' });
    addBox(caveX - 4.0, 0, caveZ, 0.35, 1.75, 8.0, wallMat, { name: 'ice maze wall' });
    addBox(caveX + 4.0, 0, caveZ + 1.2, 0.35, 1.75, 5.2, wallMat, { name: 'ice maze wall' });
    addBox(caveX - 1.6, 0, caveZ + 0.8, 0.34, 1.5, 5.7, wallMat, { name: 'ice maze wall' });
    addBox(caveX + 1.2, 0, caveZ - 0.3, 3.1, 1.45, 0.34, wallMat, { name: 'ice maze wall' });
    addPickup('key', caveX - 2.6, 0.95, caveZ + 2.8, { id: 'ice-grotto-key' });
    // Faceted crystals are entirely primitive geometry and glow without textures.
    for (const [x, z, height, color] of [[-18, -5.5, 2.5, '#69e0eb'], [-17, -10.2, 3.5, '#8beaff'], [-9.5, -10.2, 2.8, '#78caff'], [12.5, -9, 3.8, '#77e5f4'], [14.5, -6.8, 2.7, '#6ac9e7'], [-4, -20, 2.1, '#8beaff'], [5, -21, 2.8, '#6fcfe3']]) {
      const crystalMat = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.55, roughness: 0.24, metalness: 0.08, transparent: true, opacity: 0.88 });
      const crystal = addMesh(new THREE.OctahedronGeometry(0.72, 0), crystalMat, [x, height / 2, z], [0.72, height, 0.74], root);
      crystal.rotation.y = x * 0.07;
      addMesh(new THREE.OctahedronGeometry(0.4, 0), crystalMat, [x + 0.6, height * 0.35, z + 0.45], [0.62, height * 0.62, 0.6], root);
    }
    const icicleMat = mat('#d9f2f2', { roughness: 0.3, metalness: 0.1 });
    for (let i = 0; i < 8; i += 1) {
      const icicle = addMesh(new THREE.ConeGeometry(0.32 + (i % 3) * 0.08, 1.4 + (i % 4) * 0.5, 6), icicleMat, [-18 + i * 5.0, 5.7 + (i % 2) * 0.5, -23], [1, 1, 1], root);
      icicle.rotation.z = Math.sin(i) * 0.12;
    }
    addCheckpoint(0, 5.5, 'Снежный привал');
    addPoundButton(5.2, 8.5, 'Тепловой механизм');
    cage = makeCage(0, -23.3);
    enemySpawns.push({ type: 'bee', x: 4.2, z: 5.5, range: 2.8, speed: 1.4 });
    enemySpawns.push({ type: 'slime', x: -13.1, z: -8.4, range: 1.4, speed: 0.72 });
    enemySpawns.push({ type: 'boss', bossKind: 'ice', x: 0, z: -17.1, range: 3.5, speed: 0.78, name: 'Ледяной хранитель', hp: 3 });
    addPickup('key', 0, 1.12, -17.1, { id: 'ice-guardian-key', active: false, requiredBoss: true });
    for (const [x, z] of [[-4.0, 12.4], [4.2, 14.5], [-16.5, -17.5], [16.5, -19.5]]) addBreakable(x, z);
    addCoinsLine([0, 16], [0, 5.7], 10, 0.92, 0.95);
    addCoinsLine([3.6, 5.7], [9.7, -4.2], 10, 1.0, 4.1);
    addCoinsLine([-9.6, -5.2], [-13.5, -9.5], 5, 1.0, 1.1);
    addCoinsLine([0, -12.2], [0, -18.4], 5, 1.1, 1.0);
    slowZones.push({ x: 0, z: -4.0, radius: 7.2, multiplier: 0.86 });
    return { spawn: new THREE.Vector3(0, 0, 16), cage, keyHint: 'Поднимись на кристальную башню, найди грот и останови Ледяного хранителя.' };
  }

  function addFactoryWorld() {
    const metal = mat('#4d5b61', { metalness: 0.44, roughness: 0.48 });
    const metalLight = mat('#748087', { metalness: 0.5, roughness: 0.42 });
    const dark = mat('#303d43', { metalness: 0.55, roughness: 0.58 });
    const orange = mat('#de8e47', { metalness: 0.22, roughness: 0.62 });
    const yellow = mat('#f2c056', { metalness: 0.15, roughness: 0.6 });
    const lava = new THREE.MeshStandardMaterial({ color: '#ef693e', emissive: '#d63814', emissiveIntensity: 1.15, roughness: 0.31, metalness: 0.04 });
    addPlane(54, 54, '#362e31', 0, -5.6, 0, { roughness: 0.39, emissive: '#b52c13', emissiveIntensity: 0.55 });
    for (let i = 0; i < 9; i += 1) {
      const molten = addMesh(new THREE.DodecahedronGeometry(1, 0), lava, [-23 + i * 5.8, -5.1, -18 + (i % 3) * 16], [2.2, 0.28, 2.8], root, { castShadow: false });
      animated.push({ type: 'lava', mesh: molten, phase: i * 0.8 });
    }
    // Safe starting deck and the conveyor floor.
    addBox(0, -0.9, 14.6, 29, 0.9, 13.4, dark, { name: 'factory loading deck' });
    addBox(0, -0.8, 4.0, 12.8, 0.8, 9.0, metal, { name: 'moving conveyor', conveyor: [0, 0, -1.55], conveyorStripe: '#e6a84f', stripeSpeed: 2.3 });
    addBox(-10.4, -0.55, 4.0, 7.4, 0.55, 9.0, dark, { name: 'left service walkway' });
    addBox(10.4, -0.55, 4.0, 7.4, 0.55, 9.0, dark, { name: 'right service walkway' });
    for (let x = -12; x <= 12; x += 2) {
      addBox(x, -0.36, 8.4, 0.08, 0.04, 1.0, yellow, { solid: false, cameraBlock: false });
    }
    // Moving platforms create the crane approach and central lift route.
    addBox(-7.2, 0.35, -2.3, 5.6, 0.55, 5.2, metalLight, { name: 'left furnace platform' });
    addBox(0, 0.25, -4.6, 4.5, 0.55, 4.4, metalLight, { name: 'vertical cargo lift', motion: { axis: 'y', amplitude: 0.75, speed: 0.7, phase: 1.1 } });
    addBox(0, 0.2, -9.0, 4.6, 0.5, 3.7, dark, { name: 'midway iron ledge' });
    addBox(0, -0.15, -12.8, 7.4, 0.55, 4.1, metal, { name: 'boss approach bridge' });
    addBox(0, -0.75, -18.0, 19.5, 0.75, 11.0, dark, { name: 'mecha mole arena' });
    addBox(0, 0.02, -17.9, 13.5, 0.12, 7.6, mat('#59656a'), { solid: false, cameraBlock: false });
    // Climbable crane stairs to key two.
    addBox(4.4, 0, 6.4, 2.7, 0.62, 2.6, metalLight, { name: 'crane step one' });
    addBox(7.0, 0.62, 3.3, 2.65, 0.62, 2.55, metal, { name: 'crane step two' });
    addBox(9.4, 1.24, 0.1, 2.7, 0.62, 2.6, metalLight, { name: 'crane step three' });
    addBox(11.9, 1.86, -3.0, 2.8, 0.62, 2.7, metal, { name: 'crane step four' });
    addBox(14.2, 2.48, -6.0, 4.2, 0.68, 3.8, orange, { name: 'over-lava crane platform' });
    addBox(14.2, 3.16, -6.0, 0.28, 5.2, 0.28, metalLight, { name: 'crane mast' });
    addBox(12.3, 5.5, -6.0, 4.1, 0.35, 0.35, orange, { name: 'crane arm' });
    addPickup('key', 14.2, 3.55, -6.0, { id: 'factory-crane-key' });
    // A secondary lift on the loading bay is a safe shortcut back from the lower route.
    addBox(-12, 0.5, 13, 3.0, 0.4, 3.0, metalLight, { name: 'loading lift', motion: { axis: 'y', amplitude: 1.2, speed: 0.55, phase: 2.3 } });

    // Warm hazard strip, laser pylons, and piston presses away from the main walkway.
    makeLaser(-5.4, -0.2, 5.4, -0.2, 1.18, '#f15b63');
    makeLaser(4.8, -11.2, 10.2, -11.2, 1.12, '#e6597b');
    addPoundButton(0, 10.6, 'Аварийный выключатель', 'disable-laser');
    for (const [x, z, phase] of [[-4.1, 3.0, 0.2], [4.3, 3.0, 1.5], [-9, -4, 2.2]]) {
      const piston = new THREE.Group();
      piston.position.set(x, 0, z);
      root.add(piston);
      const head = addMesh(new THREE.BoxGeometry(1.1, 0.55, 1.1), orange, [0, 2.2, 0], [1, 1, 1], piston);
      addMesh(new THREE.CylinderGeometry(0.24, 0.24, 1.7, 8), metalLight, [0, 3.2, 0], [1, 1, 1], piston);
      animated.push({ type: 'piston', group: piston, head, phase });
      hazards.push({ type: 'crusher', x, z, radius: 0.85, y: 1.6, damageCooldown: 0, phase });
    }
    // Crushers are decorative moving geometry; their marked zones are the damaging hazard.
    addBox(-16.7, -0.6, -13.1, 3.2, 0.6, 11, dark, { name: 'left furnace balcony' });
    addBox(17.4, -0.6, 6.2, 3.4, 0.6, 9.3, dark, { name: 'right furnace balcony' });
    for (const [x, z, scale] of [[-19, 17, 1], [19, 17, 1.08], [-18, -19, .9], [18, -19, 1.12], [-14, 2, .8], [16, 2, .9]]) addTree(x, z, 'factory', scale);
    for (let i = 0; i < 8; i += 1) {
      addBox(-11 + i * 3.2, -0.25, -21, 1.15, 0.25, 0.8, i % 2 ? orange : metalLight, { cameraBlock: false, solid: false });
    }
    // Warning stripes along the edges of the moving belt.
    for (const x of [-5.5, 5.5]) {
      for (let i = 0; i < 6; i += 1) addBox(x, 0.015, 1 + i * 1.2, 0.09, 0.03, 0.72, yellow, { solid: false, cameraBlock: false });
    }
    addCheckpoint(0, 7.4, 'Конвейерный цех');
    const secondCheckpoint = addCheckpoint(0, -10.1, 'Перед ареной');
    secondCheckpoint.active = false;
    cage = makeCage(0, -20.5);
    enemySpawns.push({ type: 'bee', x: -8.2, z: 5.2, range: 3, speed: 1.7 });
    enemySpawns.push({ type: 'slime', x: 7, z: 12.8, range: 2.5, speed: 0.9 });
    enemySpawns.push({ type: 'boss', bossKind: 'mole', x: 0, z: -17.0, range: 4.0, speed: 0.9, name: 'Меха-Крот', hp: 3, groundPoundOnly: true });
    for (const [x, z] of [[-11, 13], [9, 14.5], [-4, 1.5], [5, 10]]) addBreakable(x, z);
    addCoinsLine([0, 17], [0, 7.8], 10, 0.93, 1.05);
    addCoinsLine([-3.8, 2.7], [0, -5.2], 10, 1.65, 2.25);
    addCoinsLine([4.3, 5.8], [14.2, -5.8], 8, 1.15, 4.55);
    addCoinsLine([0, -13.0], [0, -17.1], 2, 1.15, 1.1);
    addPickup('key', 0, 1.16, -17.0, { id: 'factory-boss-key', active: false, requiredBoss: true });
    // First key rests at the end of the conveyor assembly.
    addPickup('key', 0, 1.18, -0.25, { id: 'factory-conveyor-key' });
    return { spawn: new THREE.Vector3(0, 0, 16), cage, keyHint: 'Перепрыгивай лазеры, пользуйся подъёмниками и бей Меха-Крота сверху.' };
  }

  const worldData = index === 0 ? addForestWorld()
    : index === 1 ? addDesertWorld()
      : index === 2 ? addCloudWorld()
        : index === 3 ? addIceWorld()
          : addFactoryWorld();
  const skyDecor = new THREE.Group();
  skyDecor.name = 'distant low-poly silhouettes';
  root.add(skyDecor);
  if (index === 0) {
    for (let i = 0; i < 9; i += 1) {
      const cloud = addMesh(new THREE.SphereGeometry(1, 7, 5), new THREE.MeshStandardMaterial({ color: '#eef4df', roughness: 1, transparent: true, opacity: 0.78 }), [-22 + i * 5.3, 11 + (i % 3) * 1.4, -25 + (i % 2) * 7], [2.9, 0.68, 1.2], skyDecor, { castShadow: false });
      animated.push({ type: 'cloud', mesh: cloud, baseX: cloud.position.x, phase: i * 0.8 });
    }
  } else if (index === 4) {
    for (let i = 0; i < 8; i += 1) {
      const lightMesh = addMesh(new THREE.BoxGeometry(0.1, 4.6, 0.1), new THREE.MeshStandardMaterial({ color: '#61d5d6', emissive: '#23d9d7', emissiveIntensity: 0.3 }), [-20 + i * 5.7, 2.1, -24], [1, 1, 1], skyDecor, { castShadow: false });
      animated.push({ type: 'factoryLight', mesh: lightMesh, phase: i * 0.6 });
    }
  }

  function activateBossKey() {
    if (bossKey && !bossKey.collected) {
      bossKey.active = true;
      bossKey.group.visible = true;
      return bossKey;
    }
    return null;
  }

  function breakBox(crate) {
    if (!crate || crate.broken) return null;
    crate.broken = true;
    crate.collider.enabled = false;
    crate.mesh.visible = false;
    crate.decoration.visible = false;
    for (let i = 0; i < 6; i += 1) {
      const shard = addMesh(new THREE.BoxGeometry(0.19, 0.2, 0.18), mat(i % 2 ? '#d39b5b' : '#9a5e39'), [crate.x, 0.5, crate.z], [1, 1, 1], root);
      particles.push({ mesh: shard, velocity: new THREE.Vector3((Math.random() - 0.5) * 5, 3 + Math.random() * 3, (Math.random() - 0.5) * 5), age: 0, life: 0.65 });
    }
    return spawnBonusCoin(crate.x, 0.7, crate.z);
  }

  function setCheckpoint(checkpoint) {
    for (const point of checkpoints) {
      point.active = point === checkpoint;
      point.flagMat.color.set(point.active ? '#73d88c' : '#e85f55');
      point.flagMat.emissive.set(point.active ? '#155d3b' : '#641d19');
      point.pointLight.color.set(point.active ? '#77f29a' : '#ff695b');
      point.pointLight.intensity = point.active ? 1.15 : 0.65;
    }
  }

  function openCage() {
    if (!cage || cage.opened) return false;
    cage.opened = true;
    return true;
  }

  function update(dt, time) {
    const safeDt = Math.min(dt, 0.05);
    for (const collider of colliders) collider.delta.set(0, 0, 0);
    for (const mover of movers) {
      const { mesh, collider, motion, base, phase } = mover;
      const old = mesh.position.clone();
      const value = Math.sin(time * motion.speed + phase) * motion.amplitude;
      if (motion.axis === 'x') mesh.position.x = base.x + value;
      else if (motion.axis === 'z') mesh.position.z = base.z + value;
      else mesh.position.y = base.y + value;
      collider.minX = mesh.position.x - collider.width / 2;
      collider.maxX = mesh.position.x + collider.width / 2;
      collider.minY = mesh.position.y - collider.height / 2;
      collider.maxY = mesh.position.y + collider.height / 2;
      collider.minZ = mesh.position.z - collider.depth / 2;
      collider.maxZ = mesh.position.z + collider.depth / 2;
      collider.delta.copy(mesh.position).sub(old);
    }
    for (const block of disappearing) {
      const localTime = (time + block.phase) % block.period;
      const active = localTime < block.activeFor;
      if (active !== block.wasActive) {
        block.collider.enabled = active;
        block.mesh.visible = active;
        block.wasActive = active;
      }
      if (block.mesh.material?.emissive) block.mesh.material.emissiveIntensity = active ? 0.18 + Math.sin(time * 6) * 0.08 : 0.02;
    }
    for (const animation of animated) {
      if (animation.type === 'conveyor') {
        for (const stripe of animation.group.children) stripe.position.z = ((stripe.userData.offset + time * animation.speed) % animation.depth) - animation.depth / 2;
      } else if (animation.type === 'rotatingBeam') {
        animation.group.rotation.y = Math.sin(time * 0.8 + animation.phase) * 1.12;
      } else if (animation.type === 'water') {
        animation.mesh.position.y = animation.baseY + Math.sin(time * 1.2 + animation.phase) * 0.03;
      } else if (animation.type === 'waterBox') {
        animation.mesh.position.y = animation.baseY + Math.sin(time * 1.5) * 0.025;
      } else if (animation.type === 'ripple') {
        animation.mesh.position.x += Math.sin(time * 0.55 + animation.phase) * safeDt * 0.32;
        animation.mesh.material.opacity = 0.18 + (Math.sin(time * 1.8 + animation.phase) + 1) * 0.1;
      } else if (animation.type === 'waterfall') {
        animation.mesh.material.opacity = 0.57 + (Math.sin(time * 5.5 + animation.phase) + 1) * 0.05;
        animation.mesh.position.y = 2.47 + Math.sin(time * 6.5 + animation.phase) * 0.035;
      } else if (animation.type === 'beacon') {
        animation.mesh.rotation.y += safeDt * 1.6;
        animation.mesh.position.y = 3.0 + Math.sin(time * 2.6 + animation.phase) * 0.15;
      } else if (animation.type === 'lava') {
        animation.mesh.scale.y = 0.25 + (Math.sin(time * 1.8 + animation.phase) + 1) * 0.035;
        animation.mesh.material.emissiveIntensity = 0.82 + (Math.sin(time * 2 + animation.phase) + 1) * 0.18;
      } else if (animation.type === 'piston') {
        const amount = (Math.sin(time * 1.3 + animation.phase) + 1) * 0.5;
        animation.head.position.y = 2.2 - amount * 1.28;
        animation.group.children[1].scale.y = 0.44 + amount * 0.62;
        animation.group.children[1].position.y = 3.2 - amount * 0.62;
      } else if (animation.type === 'cloud') {
        animation.mesh.position.x = animation.baseX + Math.sin(time * 0.045 + animation.phase) * 1.5;
      } else if (animation.type === 'factoryLight') {
        animation.mesh.material.emissiveIntensity = 0.18 + (Math.sin(time * 2.3 + animation.phase) + 1) * 0.14;
      } else if (animation.type === 'poundButton' && !animation.button.pressed) {
        animation.button.top.position.y = 0.39 + Math.sin(time * 2.8 + animation.button.x) * 0.025;
        animation.button.light.intensity = 0.48 + (Math.sin(time * 3.2 + animation.button.z) + 1) * 0.13;
      }
    }
    for (const item of pickups) {
      if (!item.active || item.collected) continue;
      item.group.position.y = item.baseY + Math.sin(time * 2.2 + pickups.indexOf(item) * 0.53) * 0.13;
      item.group.rotation.y += safeDt * (item.type === 'key' ? 0.65 : 1.35);
      if (item.light) item.light.intensity = item.type === 'key' ? 1.05 + Math.sin(time * 3) * 0.15 : 0.68 + Math.sin(time * 4 + pickups.indexOf(item)) * 0.13;
    }
    if (cage?.opened) {
      cage.openProgress = Math.min(1, cage.openProgress + safeDt * 1.3);
      cage.door.rotation.y = -cage.openProgress * Math.PI * 0.62;
      cage.friend.position.y = 0.34 + Math.sin(time * 5) * 0.08;
      cage.cageLight.intensity = 0.8 + cage.openProgress * 1.4;
    }
    for (let i = particles.length - 1; i >= 0; i -= 1) {
      const p = particles[i];
      p.age += safeDt;
      p.velocity.y -= 11 * safeDt;
      p.mesh.position.addScaledVector(p.velocity, safeDt);
      p.mesh.rotation.x += safeDt * 7;
      p.mesh.rotation.z += safeDt * 6;
      if (p.age >= p.life) {
        root.remove(p.mesh);
        p.mesh.geometry.dispose();
        p.mesh.material.dispose();
        particles.splice(i, 1);
      }
    }
    for (const hazard of hazards) hazard.damageCooldown = Math.max(0, hazard.damageCooldown - safeDt);
  }

  const world = {
    index,
    config,
    root,
    colliders,
    cameraObstacles,
    pickups,
    checkpoints,
    breakables,
    enemySpawns,
    slowZones,
    hazards,
    poundButtons,
    spawn: worldData.spawn,
    cage: worldData.cage,
    keyHint: worldData.keyHint,
    update,
    activateBossKey,
    spawnBonusCoin,
    breakBox,
    setCheckpoint,
    openCage,
    pressButtonNear,
    getMoveMultiplier(x, z) {
      for (const zone of slowZones) {
        const dx = x - zone.x;
        const dz = z - zone.z;
        if (dx * dx + dz * dz < zone.radius * zone.radius) return zone.multiplier;
      }
      return 1;
    },
  };
  return world;
}
