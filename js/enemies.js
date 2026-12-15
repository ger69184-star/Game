function mesh(THREE, geometry, material, position, scale, parent) {
  const part = new THREE.Mesh(geometry, material);
  part.position.set(position[0], position[1], position[2]);
  part.scale.set(scale[0], scale[1], scale[2]);
  part.castShadow = true;
  part.receiveShadow = true;
  parent.add(part);
  return part;
}

function standard(THREE, color, extra = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness: 0.72, flatShading: true, ...extra });
}

function makeBee(THREE, scene, scale = 1, boss = false) {
  const group = new THREE.Group();
  const body = new THREE.Group();
  group.add(body);
  const yellow = standard(THREE, boss ? '#f0ae37' : '#f4cb4e', { metalness: boss ? 0.32 : 0.06, emissive: boss ? '#9c500c' : '#593b0a', emissiveIntensity: 0.14 });
  const dark = standard(THREE, boss ? '#343637' : '#292b2a', { metalness: 0.48 });
  const wingMat = new THREE.MeshStandardMaterial({ color: '#d9fbf4', roughness: 0.25, transparent: true, opacity: 0.72, side: THREE.DoubleSide, emissive: '#7dd9d3', emissiveIntensity: 0.12 });
  const eyeMat = standard(THREE, '#f7fff0', { roughness: 0.25 });
  const pupilMat = standard(THREE, '#1c201d', { roughness: 0.22 });
  mesh(THREE, new THREE.SphereGeometry(0.55, 10, 8), yellow, [0, 0.94, 0], [0.78, 0.58, 0.82], body);
  mesh(THREE, new THREE.SphereGeometry(0.4, 10, 7), yellow, [0, 1.22, 0.32], [0.75, 0.72, 0.6], body);
  for (const side of [-1, 1]) {
    mesh(THREE, new THREE.BoxGeometry(0.15, 0.99, 1.05), dark, [side * 0.11, 0.91, -0.02], [1, 1, 1], body);
    mesh(THREE, new THREE.SphereGeometry(0.13, 8, 6), eyeMat, [side * 0.17, 1.27, 0.76], [0.72, 0.84, 0.5], body);
    mesh(THREE, new THREE.SphereGeometry(0.065, 8, 6), pupilMat, [side * 0.17, 1.27, 0.807], [0.75, 0.9, 0.5], body);
    const wing = mesh(THREE, new THREE.SphereGeometry(0.4, 8, 6), wingMat, [side * 0.58, 1.49, -0.12], [0.82, 0.11, 0.43], body);
    wing.rotation.z = side * -0.25;
  }
  const stinger = mesh(THREE, new THREE.ConeGeometry(0.15, 0.42, 7), dark, [0, 0.65, -0.78], [1, 1, 1], body);
  stinger.rotation.x = Math.PI / 2;
  const antennaMat = standard(THREE, '#48423a');
  for (const side of [-1, 1]) {
    const antenna = mesh(THREE, new THREE.CylinderGeometry(0.025, 0.035, 0.36, 6), antennaMat, [side * 0.2, 1.68, 0.2], [1, 1, 1], body);
    antenna.rotation.z = side * -0.34;
    mesh(THREE, new THREE.SphereGeometry(0.065, 7, 5), yellow, [side * 0.265, 1.86, 0.2], [1, 1, 1], body);
  }
  if (boss) {
    mesh(THREE, new THREE.TorusGeometry(0.58, 0.075, 6, 12), standard(THREE, '#e2a340', { metalness: 0.45 }), [0, 0.96, 0], [1, 1, 1], body).rotation.x = Math.PI / 2;
    const armor = mesh(THREE, new THREE.BoxGeometry(1.0, 0.12, 0.12), dark, [0, 0.77, 0.69], [1, 1, 1], body);
    armor.rotation.y = Math.PI / 2;
  }
  body.scale.setScalar(scale);
  scene.add(group);
  return group;
}

function makeSlime(THREE, scene, scale = 1, boss = false) {
  const group = new THREE.Group();
  const green = standard(THREE, boss ? '#bb8f43' : '#74c56e', { roughness: 0.36, metalness: 0.04, emissive: boss ? '#5d3b12' : '#16491e', emissiveIntensity: 0.12 });
  const spike = standard(THREE, boss ? '#80633d' : '#418d4e');
  const eye = standard(THREE, '#f6f0cf', { roughness: 0.25 });
  const pupil = standard(THREE, '#25231d');
  mesh(THREE, new THREE.SphereGeometry(0.66, 9, 7), green, [0, 0.58, 0], [0.77, 0.77, 0.72], group);
  mesh(THREE, new THREE.SphereGeometry(0.13, 8, 6), eye, [-0.23, 0.77, 0.49], [0.95, 1.15, 0.55], group);
  mesh(THREE, new THREE.SphereGeometry(0.13, 8, 6), eye, [0.23, 0.77, 0.49], [0.95, 1.15, 0.55], group);
  mesh(THREE, new THREE.SphereGeometry(0.06, 7, 5), pupil, [-0.22, 0.75, 0.55], [1, 1, 0.55], group);
  mesh(THREE, new THREE.SphereGeometry(0.06, 7, 5), pupil, [0.24, 0.75, 0.55], [1, 1, 0.55], group);
  const mouth = mesh(THREE, new THREE.TorusGeometry(0.105, 0.024, 5, 9), pupil, [0, 0.48, 0.54], [1, 0.75, 0.5], group);
  mouth.rotation.z = Math.PI;
  for (let i = 0; i < 5; i += 1) {
    const angle = (i / 5) * Math.PI * 2;
    const thorn = mesh(THREE, new THREE.ConeGeometry(0.13, 0.31, 5), spike, [Math.cos(angle) * 0.38, 1.0, Math.sin(angle) * 0.34], [1, 1, 1], group);
    thorn.rotation.z = -Math.cos(angle) * 0.52;
    thorn.rotation.x = Math.sin(angle) * 0.42;
  }
  group.scale.setScalar(scale);
  scene.add(group);
  return group;
}

function makeMole(THREE, scene, scale = 1) {
  const group = new THREE.Group();
  const steel = standard(THREE, '#59656b', { metalness: 0.64, roughness: 0.37 });
  const dark = standard(THREE, '#30373c', { metalness: 0.5, roughness: 0.43 });
  const orange = standard(THREE, '#d88843', { metalness: 0.34, roughness: 0.37, emissive: '#783317', emissiveIntensity: 0.2 });
  const eye = new THREE.MeshStandardMaterial({ color: '#ff7972', emissive: '#f0352f', emissiveIntensity: 1.2, roughness: 0.24 });
  mesh(THREE, new THREE.SphereGeometry(0.85, 10, 8), dark, [0, 1.2, 0], [1.18, 0.92, 0.94], group);
  mesh(THREE, new THREE.BoxGeometry(1.65, 0.6, 0.95), steel, [0, 1.65, 0], [1, 1, 1], group);
  mesh(THREE, new THREE.BoxGeometry(1.25, 0.13, 0.14), orange, [0, 1.98, 0.19], [1, 1, 1], group);
  mesh(THREE, new THREE.SphereGeometry(0.45, 8, 6), steel, [0, 1.35, 0.69], [1, 0.72, 0.84], group);
  const drill = mesh(THREE, new THREE.ConeGeometry(0.35, 0.8, 8), orange, [0, 1.34, 1.2], [1, 1, 1], group);
  drill.rotation.x = Math.PI / 2;
  for (const side of [-1, 1]) {
    mesh(THREE, new THREE.SphereGeometry(0.12, 8, 6), eye, [side * 0.46, 1.72, 0.59], [1, 1, 0.6], group);
    mesh(THREE, new THREE.BoxGeometry(0.5, 0.25, 0.45), dark, [side * 0.76, 0.76, 0], [1, 1, 1], group);
    mesh(THREE, new THREE.CylinderGeometry(0.18, 0.2, 0.62, 8), orange, [side * 0.83, 0.42, 0.05], [1, 1, 1], group);
    mesh(THREE, new THREE.BoxGeometry(0.7, 0.14, 0.7), dark, [side * 0.8, 0.12, 0], [1, 1, 1], group);
    const bolt = mesh(THREE, new THREE.CylinderGeometry(0.055, 0.055, 0.06, 8), steel, [side * 0.8, 0.77, 0.24], [1, 1, 1], group);
    bolt.rotation.x = Math.PI / 2;
  }
  const drillRing = mesh(THREE, new THREE.TorusGeometry(0.4, 0.07, 7, 12), steel, [0, 1.34, 1.02], [1, 1, 1], group);
  drillRing.rotation.x = Math.PI / 2;
  group.scale.setScalar(scale);
  scene.add(group);
  return group;
}

function makeIceGolem(THREE, scene, scale = 1) {
  const group = new THREE.Group();
  const ice = standard(THREE, '#83d9e8', { metalness: 0.16, roughness: 0.28, emissive: '#2186a0', emissiveIntensity: 0.42, transparent: true, opacity: 0.93 });
  const deep = standard(THREE, '#386c91', { metalness: 0.3, roughness: 0.36, emissive: '#174865', emissiveIntensity: 0.26 });
  const glow = new THREE.MeshStandardMaterial({ color: '#d7ffff', emissive: '#78f3ff', emissiveIntensity: 1.45, roughness: 0.2 });
  mesh(THREE, new THREE.DodecahedronGeometry(0.83, 0), ice, [0, 1.02, 0], [1.0, 1.15, 0.78], group);
  mesh(THREE, new THREE.IcosahedronGeometry(0.52, 0), deep, [0, 1.79, 0.08], [0.92, 0.82, 0.76], group);
  mesh(THREE, new THREE.OctahedronGeometry(0.33, 0), ice, [0, 2.48, 0.08], [0.65, 1.0, 0.65], group);
  for (const side of [-1, 1]) {
    mesh(THREE, new THREE.OctahedronGeometry(0.46, 0), deep, [side * 0.92, 1.58, 0.03], [0.82, 1.2, 0.82], group);
    mesh(THREE, new THREE.BoxGeometry(0.48, 0.66, 0.48), ice, [side * 0.5, 0.54, 0.03], [1, 1, 1], group);
    mesh(THREE, new THREE.OctahedronGeometry(0.34, 0), deep, [side * 0.46, 0.12, 0.11], [1.15, 0.48, 1.0], group);
    mesh(THREE, new THREE.SphereGeometry(0.12, 8, 6), glow, [side * 0.2, 1.87, 0.63], [1, 1, 0.6], group);
    const shoulderSpike = mesh(THREE, new THREE.ConeGeometry(0.2, 0.72, 5), ice, [side * 0.78, 2.05, -0.02], [1, 1, 1], group);
    shoulderSpike.rotation.z = side * -0.5;
  }
  const crown = mesh(THREE, new THREE.ConeGeometry(0.23, 0.75, 5), glow, [0, 2.88, -0.02], [1, 1, 1], group);
  crown.rotation.z = 0.1;
  group.scale.setScalar(scale);
  scene.add(group);
  return group;
}

function makeScorpion(THREE, scene, scale = 1) {
  const group = new THREE.Group();
  const bodyMat = standard(THREE, '#ba8439', { metalness: 0.3, roughness: 0.51 });
  const dark = standard(THREE, '#644b31', { metalness: 0.38 });
  const eye = new THREE.MeshStandardMaterial({ color: '#ff6f5e', emissive: '#f33428', emissiveIntensity: 0.9 });
  mesh(THREE, new THREE.SphereGeometry(0.7, 9, 7), bodyMat, [0, 0.8, 0], [1.1, 0.55, 0.85], group);
  for (let i = 0; i < 4; i += 1) {
    const part = mesh(THREE, new THREE.SphereGeometry(0.31, 8, 6), bodyMat, [0, 0.78, -0.56 - i * 0.38], [0.8 - i * 0.08, 0.48 - i * 0.035, 0.84], group);
    part.rotation.x = -0.2;
  }
  for (const side of [-1, 1]) {
    mesh(THREE, new THREE.SphereGeometry(0.1, 8, 6), eye, [side * 0.29, 1.01, 0.55], [1, 1, 0.65], group);
    const claw = mesh(THREE, new THREE.ConeGeometry(0.22, 0.64, 6), dark, [side * 0.88, 0.58, 0.69], [1, 1, 1], group);
    claw.rotation.z = side * -0.82;
    for (let i = 0; i < 3; i += 1) {
      const leg = mesh(THREE, new THREE.CylinderGeometry(0.045, 0.055, 0.75, 6), dark, [side * (0.43 + (i % 2) * 0.12), 0.38, -0.12 - i * 0.31], [1, 1, 1], group);
      leg.rotation.z = side * (i % 2 ? -0.67 : 0.67);
    }
  }
  const tail = mesh(THREE, new THREE.CylinderGeometry(0.12, 0.18, 1.15, 7), bodyMat, [0, 1.42, -1.58], [1, 1, 1], group);
  tail.rotation.x = -0.65;
  mesh(THREE, new THREE.ConeGeometry(0.23, 0.52, 7), dark, [0, 1.9, -1.98], [1, 1, 1], group);
  group.scale.setScalar(scale);
  scene.add(group);
  return group;
}

export function createEnemies(THREE, scene, level) {
  const enemies = [];
  for (const spawn of level.enemySpawns) {
    const boss = spawn.type === 'boss';
    const scale = boss ? (spawn.bossKind === 'mole' ? 1.05 : 1.12) : 0.68;
    let group;
    if (spawn.bossKind === 'mole') group = makeMole(THREE, scene, scale);
    else if (spawn.bossKind === 'ice') group = makeIceGolem(THREE, scene, 0.9);
    else if (spawn.bossKind === 'scorpion') group = makeScorpion(THREE, scene, 0.88);
    else if (spawn.type === 'slime' && !boss) group = makeSlime(THREE, scene, scale, false);
    else if (boss) group = makeBee(THREE, scene, 1.25, true);
    else if (spawn.type === 'bee') group = makeBee(THREE, scene, scale, false);
    else group = makeSlime(THREE, scene, scale, false);

    group.position.set(spawn.x, 0, spawn.z);
    enemies.push({
      ...spawn,
      group,
      boss,
      hp: spawn.hp || (boss ? 3 : 1),
      maxHp: spawn.hp || (boss ? 3 : 1),
      alive: true,
      homeX: spawn.x,
      homeZ: spawn.z,
      direction: 1,
      phase: Math.random() * Math.PI * 2,
      hitCooldown: 0,
      contactCooldown: 0,
      chargeTimer: boss ? 2.5 + Math.random() * 1.4 : 0,
      chargeDirection: new THREE.Vector3(1, 0, 0),
      chargeActive: false,
      groundPoundOnly: Boolean(spawn.groundPoundOnly),
      defeatedSent: false,
      debris: [],
    });
  }
  return enemies;
}

export function getBoss(enemies) {
  return enemies.find((enemy) => enemy.boss && enemy.alive) || null;
}

function horizontalDistance(enemy, player) {
  return Math.hypot(enemy.group.position.x - player.root.position.x, enemy.group.position.z - player.root.position.z);
}

export function attackEnemies(THREE, enemies, kind, player, level) {
  const events = [];
  for (const enemy of enemies) {
    if (!enemy.alive || enemy.hitCooldown > 0) continue;
    const distance = horizontalDistance(enemy, player);
    const hitRange = enemy.boss ? (enemy.bossKind === 'mole' ? 3.25 : 2.8) : 1.75;
    if (distance > hitRange) continue;
    if (enemy.boss && enemy.groundPoundOnly && kind !== 'stomp') continue;
    if (enemy.boss && kind !== 'stomp' && kind !== 'dash') continue;
    if (!enemy.boss && kind !== 'stomp' && kind !== 'dash' && kind !== 'head') continue;
    enemy.hp -= 1;
    enemy.hitCooldown = enemy.boss ? 0.72 : 0.48;
    enemy.group.traverse((part) => {
      if (part.isMesh && part.material?.emissive) {
        const original = part.material.emissiveIntensity;
        part.material.emissiveIntensity = Math.max(original, 0.8);
        setTimeout(() => {
          if (part.material) part.material.emissiveIntensity = original;
        }, 170);
      }
    });
    if (enemy.hp <= 0) {
      enemy.alive = false;
      enemy.group.visible = false;
      const burstPalette = enemy.boss ? ['#ffd66d', '#f7954d', '#fff0b2'] : ['#f5d361', '#97ebc0', '#d9f1ff'];
      for (let i = 0; i < (enemy.boss ? 14 : 8); i += 1) {
        const color = burstPalette[i % burstPalette.length];
        const shard = new THREE.Mesh(new THREE.OctahedronGeometry(enemy.boss ? 0.19 : 0.12, 0), new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.36, roughness: 0.45 }));
        shard.position.copy(enemy.group.position).add(new THREE.Vector3((Math.random() - 0.5) * 0.7, 0.7 + Math.random() * 1.0, (Math.random() - 0.5) * 0.7));
        shard.castShadow = false;
        enemy.group.parent?.add(shard);
        enemy.debris.push({ mesh: shard, velocity: new THREE.Vector3((Math.random() - 0.5) * 7, 2.2 + Math.random() * 4.2, (Math.random() - 0.5) * 7), age: 0, life: 0.62 + Math.random() * 0.24 });
      }
      events.push({ type: enemy.boss ? 'bossDefeated' : 'enemyDefeated', enemy, position: enemy.group.position.clone() });
    } else {
      events.push({ type: enemy.boss ? 'bossHit' : 'enemyHit', enemy, position: enemy.group.position.clone(), remaining: enemy.hp });
    }
  }
  return events;
}

export function updateEnemies(THREE, enemies, dt, time, player, level) {
  const events = [];
  const safeDt = Math.min(dt, 0.05);
  for (const enemy of enemies) {
    for (let i = (enemy.debris || []).length - 1; i >= 0; i -= 1) {
      const particle = enemy.debris[i];
      particle.age += safeDt;
      particle.velocity.y -= 10.5 * safeDt;
      particle.mesh.position.addScaledVector(particle.velocity, safeDt);
      particle.mesh.rotation.x += safeDt * 8;
      particle.mesh.rotation.z += safeDt * 7;
      particle.mesh.scale.multiplyScalar(Math.max(0.5, 1 - safeDt * 0.8));
      if (particle.age >= particle.life) {
        particle.mesh.parent?.remove(particle.mesh);
        particle.mesh.geometry.dispose();
        particle.mesh.material.dispose();
        enemy.debris.splice(i, 1);
      }
    }
    if (!enemy.alive) continue;
    enemy.hitCooldown = Math.max(0, enemy.hitCooldown - safeDt);
    enemy.contactCooldown = Math.max(0, enemy.contactCooldown - safeDt);
    const group = enemy.group;
    const pos = group.position;
    const bob = Math.sin(time * (enemy.boss ? 3.3 : 4.2) + enemy.phase) * (enemy.type === 'bee' || enemy.boss ? 0.12 : 0.055);

    if (enemy.boss) {
      enemy.chargeTimer -= safeDt;
      const dx = player.root.position.x - pos.x;
      const dz = player.root.position.z - pos.z;
      const dist = Math.hypot(dx, dz);
      if (enemy.chargeTimer <= 0 && dist < 12) {
        enemy.chargeActive = true;
        enemy.chargeTimer = 2.5;
        enemy.chargeDirection.set(dx, 0, dz);
        if (enemy.chargeDirection.lengthSq() > 0.001) enemy.chargeDirection.normalize();
        events.push({ type: 'bossWindup', enemy });
      }
      if (enemy.chargeActive) {
        pos.x += enemy.chargeDirection.x * safeDt * (enemy.bossKind === 'mole' ? 5.8 : 4.8);
        pos.z += enemy.chargeDirection.z * safeDt * (enemy.bossKind === 'mole' ? 5.8 : 4.8);
        if (enemy.chargeTimer < 1.75) enemy.chargeActive = false;
      } else {
        const targetX = enemy.homeX + Math.sin(time * 0.5 + enemy.phase) * enemy.range;
        const targetZ = enemy.homeZ + Math.cos(time * 0.35 + enemy.phase) * (enemy.range * 0.42);
        pos.x += (targetX - pos.x) * Math.min(1, safeDt * 1.2);
        pos.z += (targetZ - pos.z) * Math.min(1, safeDt * 1.2);
      }
      pos.y = enemy.bossKind === 'bee' ? 0.52 + bob : 0.02 + Math.abs(bob) * 0.25;
      group.rotation.y = Math.atan2(dx, dz);
      if (enemy.bossKind === 'mole') group.rotation.z = enemy.chargeActive ? Math.sin(time * 16) * 0.08 : Math.sin(time * 2.7) * 0.025;
      if (enemy.chargeActive && dist < (enemy.bossKind === 'mole' ? 2.2 : 1.8) && enemy.contactCooldown <= 0) {
        enemy.contactCooldown = 1.2;
        const hurt = player.damage(pos);
        if (hurt) events.push({ type: 'playerHurt', enemy });
      }
    } else {
      if (enemy.type === 'bee') {
        pos.x = enemy.homeX + Math.sin(time * enemy.speed + enemy.phase) * enemy.range;
        pos.z = enemy.homeZ + Math.cos(time * enemy.speed * 0.5 + enemy.phase) * 0.55;
        pos.y = 0.55 + bob;
      } else {
        pos.z = enemy.homeZ + Math.sin(time * enemy.speed + enemy.phase) * enemy.range;
        pos.x = enemy.homeX + Math.cos(time * enemy.speed * 0.65 + enemy.phase) * 0.28;
        pos.y = Math.max(0, bob * 0.42);
        group.scale.y = (enemy.type === 'slime' ? 1 : 1) * (1 + Math.sin(time * 5 + enemy.phase) * 0.055);
      }
      const moveDir = enemy.type === 'bee' ? Math.cos(time * enemy.speed + enemy.phase) : Math.cos(time * enemy.speed + enemy.phase);
      group.rotation.y = moveDir < 0 ? Math.PI : 0;
    }

    const distance = horizontalDistance(enemy, player);
    const vertical = player.root.position.y - pos.y;
    if (player.dashTimer > 0 && distance < (enemy.boss ? 2.7 : 1.45)) {
      const hitEvents = attackEnemies(THREE, [enemy], 'dash', player, level);
      events.push(...hitEvents);
    }

    // A clean hop on a little enemy defeats it and springs Barney back into the air.
    if (!enemy.boss && player.velocity.y < -0.5 && vertical > 0.48 && vertical < 1.75 && distance < 0.92 && enemy.contactCooldown <= 0) {
      enemy.contactCooldown = 0.75;
      const hitEvents = attackEnemies(THREE, [enemy], 'head', player, level);
      events.push(...hitEvents);
      if (hitEvents.length) {
        player.bounce(8.3);
        events.push({ type: 'enemyBounce', enemy });
      }
    }

    const touchRange = enemy.boss ? (enemy.bossKind === 'mole' ? 1.6 : 1.35) : 0.82;
    if (distance < touchRange && Math.abs(vertical) < (enemy.boss ? 2.2 : 1.35) && enemy.contactCooldown <= 0 && player.dashTimer <= 0) {
      enemy.contactCooldown = enemy.boss ? 0.85 : 0.95;
      const hurt = player.damage(pos);
      if (hurt) events.push({ type: 'playerHurt', enemy });
    }
  }
  return events;
}
