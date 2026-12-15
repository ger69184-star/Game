const FUR_LIGHT = '#e7c08c';

export class Player {
  constructor(THREE, scene, skin) {
    this.THREE = THREE;
    this.scene = scene;
    this.radius = 0.39;
    this.height = 1.72;
    this.root = new THREE.Group();
    this.root.name = 'Barney';
    this.visual = new THREE.Group();
    this.root.add(this.visual);
    this.scene.add(this.root);

    this.fur = new THREE.MeshStandardMaterial({ color: '#9a6846', roughness: 0.93, flatShading: true });
    this.bellyMaterial = new THREE.MeshStandardMaterial({ color: '#e6bb86', roughness: 1, flatShading: true });
    this.innerEarMaterial = new THREE.MeshStandardMaterial({ color: '#d9987a', roughness: 1, flatShading: true });
    this.darkMaterial = new THREE.MeshStandardMaterial({ color: '#352820', roughness: 0.8, flatShading: true });
    this.eyeWhite = new THREE.MeshStandardMaterial({ color: '#fff7dd', roughness: 0.55 });
    this.eyeBlack = new THREE.MeshStandardMaterial({ color: '#1f211d', roughness: 0.3 });
    this.parts = {};
    this.accessory = new this.THREE.Group();
    this.visual.add(this.accessory);
    this.sphereGeometry = new THREE.SphereGeometry(1, 12, 9);
    this.cylinderGeometry = new THREE.CylinderGeometry(1, 1, 1, 10, 1, false);
    this.updateTime = 0;

    this.#buildBear();
    this.setSkin(skin);
    this.position = this.root.position;
    this.velocity = new THREE.Vector3();
    this.facing = new THREE.Vector3(0, 0, -1);
    this.yaw = Math.PI;
    this.grounded = false;
    this.groundCollider = null;
    this.jumpsUsed = 0;
    this.flipAngle = 0;
    this.dashTimer = 0;
    this.dashCooldown = 0;
    this.dashDirection = new THREE.Vector3(0, 0, -1);
    this.pounding = false;
    this.invulnerability = 0;
    this.stunTime = 0;
    this.hearts = 3;
    this.maxHearts = 3;
    this.checkpoint = new THREE.Vector3(0, 0, 16);
    this.root.position.copy(this.checkpoint);
  }

  #makeMesh(geometry, material, parent, position, scale, name = '') {
    const mesh = new this.THREE.Mesh(geometry, material);
    mesh.position.set(position[0], position[1], position[2]);
    mesh.scale.set(scale[0], scale[1], scale[2]);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    if (name) mesh.name = name;
    parent.add(mesh);
    return mesh;
  }

  #buildBear() {
    const T = this.THREE;
    const sphere = this.sphereGeometry;
    const group = this.visual;
    const torso = this.#makeMesh(sphere, this.fur, group, [0, 0.78, 0], [0.39, 0.52, 0.32], 'soft round body');
    const belly = this.#makeMesh(sphere, this.bellyMaterial, group, [0, 0.79, 0.247], [0.27, 0.365, 0.105], 'honey-coloured belly');
    const head = this.#makeMesh(sphere, this.fur, group, [0, 1.48, 0.015], [0.43, 0.42, 0.375], 'bear head');
    const earL = this.#makeMesh(sphere, this.fur, group, [-0.315, 1.79, -0.005], [0.17, 0.18, 0.14], 'left ear');
    const earR = this.#makeMesh(sphere, this.fur, group, [0.315, 1.79, -0.005], [0.17, 0.18, 0.14], 'right ear');
    const innerL = this.#makeMesh(sphere, this.innerEarMaterial, group, [-0.315, 1.80, 0.104], [0.085, 0.095, 0.037], 'inner left ear');
    const innerR = this.#makeMesh(sphere, this.innerEarMaterial, group, [0.315, 1.80, 0.104], [0.085, 0.095, 0.037], 'inner right ear');
    const muzzle = this.#makeMesh(sphere, this.bellyMaterial, group, [0, 1.365, 0.321], [0.235, 0.155, 0.205], 'muzzle');
    const nose = this.#makeMesh(sphere, this.darkMaterial, group, [0, 1.475, 0.503], [0.095, 0.065, 0.06], 'button nose');
    const eyeL = this.#makeMesh(sphere, this.eyeWhite, group, [-0.16, 1.55, 0.324], [0.068, 0.082, 0.045], 'left eye white');
    const eyeR = this.#makeMesh(sphere, this.eyeWhite, group, [0.16, 1.55, 0.324], [0.068, 0.082, 0.045], 'right eye white');
    const pupilL = this.#makeMesh(sphere, this.eyeBlack, group, [-0.155, 1.548, 0.361], [0.033, 0.05, 0.025], 'left pupil');
    const pupilR = this.#makeMesh(sphere, this.eyeBlack, group, [0.165, 1.548, 0.361], [0.033, 0.05, 0.025], 'right pupil');
    const smile = this.#makeMesh(sphere, this.darkMaterial, group, [0, 1.29, 0.481], [0.075, 0.018, 0.015], 'smile');
    const tail = this.#makeMesh(sphere, this.fur, group, [0, 0.67, -0.36], [0.14, 0.14, 0.14], 'tiny tail');

    const armL = new T.Group();
    armL.position.set(-0.37, 1.075, 0.005);
    const armR = new T.Group();
    armR.position.set(0.37, 1.075, 0.005);
    group.add(armL, armR);
    this.#makeMesh(sphere, this.fur, armL, [0, -0.23, 0.015], [0.16, 0.31, 0.17], 'left arm');
    this.#makeMesh(sphere, this.fur, armL, [0, -0.43, 0.07], [0.17, 0.14, 0.17], 'left paw');
    this.#makeMesh(sphere, this.fur, armR, [0, -0.23, 0.015], [0.16, 0.31, 0.17], 'right arm');
    this.#makeMesh(sphere, this.fur, armR, [0, -0.43, 0.07], [0.17, 0.14, 0.17], 'right paw');

    const legL = new T.Group();
    legL.position.set(-0.18, 0.42, 0.015);
    const legR = new T.Group();
    legR.position.set(0.18, 0.42, 0.015);
    group.add(legL, legR);
    this.#makeMesh(sphere, this.fur, legL, [0, -0.19, 0], [0.17, 0.245, 0.18], 'left leg');
    this.#makeMesh(sphere, this.fur, legL, [0, -0.36, 0.085], [0.19, 0.115, 0.24], 'left foot');
    this.#makeMesh(sphere, this.fur, legR, [0, -0.19, 0], [0.17, 0.245, 0.18], 'right leg');
    this.#makeMesh(sphere, this.fur, legR, [0, -0.36, 0.085], [0.19, 0.115, 0.24], 'right foot');

    const backpack = new T.Group();
    backpack.position.set(0, 0.95, -0.34);
    backpack.rotation.x = Math.PI / 2;
    group.add(backpack);
    const barrel = new T.Mesh(new T.CylinderGeometry(0.19, 0.21, 0.43, 10), new T.MeshStandardMaterial({ color: '#aa783e', roughness: 0.84, flatShading: true }));
    barrel.castShadow = true;
    barrel.receiveShadow = true;
    backpack.add(barrel);
    const band = new T.Mesh(new T.TorusGeometry(0.193, 0.024, 5, 12), new T.MeshStandardMaterial({ color: '#f2c85f', roughness: 0.58, metalness: 0.08 }));
    band.rotation.x = Math.PI / 2;
    band.position.y = 0.12;
    backpack.add(band);
    const bung = new T.Mesh(new T.CylinderGeometry(0.055, 0.055, 0.035, 8), new T.MeshStandardMaterial({ color: '#d2a24d', roughness: 0.62 }));
    bung.position.set(0, 0.235, 0);
    backpack.add(bung);

    this.parts = { torso, belly, head, earL, earR, innerL, innerR, muzzle, nose, eyeL, eyeR, pupilL, pupilR, smile, tail, armL, armR, legL, legR, backpack };
    this.visual.rotation.order = 'YXZ';
  }

  setSkin(skin) {
    if (!skin) return;
    this.skinData = skin;
    this.fur.color.set(skin.color || '#9a6846');
    this.bellyMaterial.color.set(skin.belly || FUR_LIGHT);
    this.accessory.traverse((object) => {
      if (!object.isMesh) return;
      if (object.geometry && object.geometry !== this.sphereGeometry) object.geometry.dispose();
      const materials = Array.isArray(object.material) ? object.material : [object.material];
      materials.filter(Boolean).forEach((material) => material.dispose());
    });
    this.accessory.clear();
    this.accessory.position.set(0, 0, 0);
    const T = this.THREE;
    const makeMat = (color, options = {}) => new T.MeshStandardMaterial({ color, roughness: 0.7, flatShading: true, ...options });
    const add = (geometry, material, position, scale = [1, 1, 1], rotation = null) => {
      const mesh = new T.Mesh(geometry, material);
      mesh.position.set(position[0], position[1], position[2]);
      mesh.scale.set(scale[0], scale[1], scale[2]);
      if (rotation) mesh.rotation.set(rotation[0], rotation[1], rotation[2]);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      this.accessory.add(mesh);
      return mesh;
    };
    const hat = skin.hat || 'none';
    if (hat === 'pirate') {
      const black = makeMat('#342d29');
      const red = makeMat('#a94835');
      const white = makeMat('#f5e5bd');
      add(new T.CylinderGeometry(0.37, 0.37, 0.065, 12), black, [0, 1.875, 0.015]);
      add(new T.CylinderGeometry(0.265, 0.285, 0.18, 10), red, [0, 1.985, 0.005]);
      add(new T.ConeGeometry(0.255, 0.23, 10), red, [0, 2.16, 0.005]);
      add(this.sphereGeometry, white, [0.055, 2.05, 0.261], [0.047, 0.052, 0.028]);
      add(new T.BoxGeometry(0.18, 0.042, 0.035), black, [-0.155, 1.57, 0.372], [1, 1, 1], [0, 0, -0.14]);
      add(this.sphereGeometry, black, [-0.16, 1.55, 0.37], [0.105, 0.093, 0.055]);
    } else if (hat === 'cyber') {
      const shell = makeMat('#243c49', { metalness: 0.48, roughness: 0.34 });
      const neon = new T.MeshStandardMaterial({ color: '#65f5d8', emissive: '#24cdb1', emissiveIntensity: 1.3, roughness: 0.3 });
      const blue = new T.MeshStandardMaterial({ color: '#7ee7ff', emissive: '#31b9ee', emissiveIntensity: 0.8 });
      add(new T.BoxGeometry(0.59, 0.15, 0.085), shell, [0, 1.55, 0.354]);
      add(new T.BoxGeometry(0.45, 0.035, 0.025), neon, [0, 1.55, 0.405]);
      add(new T.CylinderGeometry(0.035, 0.045, 0.23, 8), shell, [-0.16, 1.99, 0]);
      add(this.sphereGeometry, neon, [-0.16, 2.115, 0], [0.075, 0.075, 0.075]);
      add(new T.CylinderGeometry(0.035, 0.045, 0.18, 8), shell, [0.17, 1.97, 0]);
      add(this.sphereGeometry, blue, [0.17, 2.075, 0], [0.065, 0.065, 0.065]);
    } else if (hat === 'crown') {
      const gold = new T.MeshStandardMaterial({ color: '#ffd15c', metalness: 0.48, roughness: 0.32, emissive: '#a76d16', emissiveIntensity: 0.22 });
      const jewel = new T.MeshStandardMaterial({ color: '#ec5667', metalness: 0.16, roughness: 0.33, emissive: '#9b2636', emissiveIntensity: 0.3 });
      add(new T.CylinderGeometry(0.29, 0.31, 0.11, 10), gold, [0, 1.94, 0]);
      const points = 5;
      for (let i = 0; i < points; i += 1) {
        const angle = (i / points) * Math.PI * 2;
        add(new T.ConeGeometry(0.105, 0.24, 5), gold, [Math.cos(angle) * 0.22, 2.095, Math.sin(angle) * 0.17], [1, 1, 1], [0, 0, -angle]);
      }
      add(this.sphereGeometry, jewel, [0, 1.95, 0.29], [0.07, 0.07, 0.045]);
    } else if (hat === 'ninja') {
      const cloth = makeMat('#a83f4b');
      const dark = makeMat('#252d32');
      add(new T.BoxGeometry(0.67, 0.115, 0.105), dark, [0, 1.62, 0.31]);
      add(new T.BoxGeometry(0.69, 0.075, 0.12), cloth, [0, 1.755, 0.18]);
      add(new T.BoxGeometry(0.2, 0.06, 0.04), cloth, [0.36, 1.75, 0.08], [1, 1, 1], [0, 0, -0.18]);
      add(new T.BoxGeometry(0.2, 0.06, 0.04), cloth, [0.46, 1.68, 0.02], [1, 1, 1], [0, 0, 0.2]);
      add(new T.BoxGeometry(0.35, 0.022, 0.035), makeMat('#e9d8a5'), [0, 1.61, 0.383]);
    }
  }

  setCheckpoint(position) {
    this.checkpoint.set(position.x, position.y, position.z);
  }

  teleport(position, fullHealth = false) {
    this.root.position.set(position.x, position.y, position.z);
    this.velocity.set(0, 0, 0);
    this.grounded = false;
    this.groundCollider = null;
    this.jumpsUsed = 0;
    this.dashTimer = 0;
    this.pounding = false;
    this.flipAngle = 0;
    if (fullHealth) this.hearts = this.maxHearts;
  }

  respawn(fullHealth = false) {
    this.teleport(this.checkpoint, fullHealth);
    this.invulnerability = 1.5;
    this.stunTime = 0;
  }

  damage(fromPosition = null) {
    if (this.invulnerability > 0 || this.hearts <= 0) return false;
    this.hearts = Math.max(0, this.hearts - 1);
    this.invulnerability = 1.35;
    this.stunTime = 0.3;
    if (fromPosition) {
      const away = this.root.position.clone().sub(fromPosition);
      away.y = 0;
      if (away.lengthSq() > 0.001) away.normalize();
      this.velocity.x = away.x * 5.4;
      this.velocity.z = away.z * 5.4;
    } else {
      this.velocity.x = -Math.sin(this.yaw) * 4.4;
      this.velocity.z = -Math.cos(this.yaw) * 4.4;
    }
    this.velocity.y = 4.2;
    this.grounded = false;
    this.groundCollider = null;
    return true;
  }

  bounce(power = 9.8) {
    this.velocity.y = power;
    this.grounded = false;
    this.groundCollider = null;
    this.jumpsUsed = 1;
    this.pounding = false;
  }

  idle(dt) {
    this.updateTime += Math.min(dt, 0.05);
    const wasGrounded = this.grounded;
    this.grounded = true;
    this.#animate(dt, 0);
    this.grounded = wasGrounded;
  }

  update(dt, input, level) {
    const events = [];
    const T = this.THREE;
    const safeDt = Math.min(dt, 0.04);
    this.updateTime += safeDt;
    this.invulnerability = Math.max(0, this.invulnerability - safeDt);
    this.dashCooldown = Math.max(0, this.dashCooldown - safeDt);
    this.stunTime = Math.max(0, this.stunTime - safeDt);

    if (this.grounded && this.groundCollider?.enabled !== false) {
      const drift = this.groundCollider?.delta;
      if (drift) this.root.position.add(drift);
      if (this.groundCollider?.conveyor) this.root.position.addScaledVector(this.groundCollider.conveyor, safeDt);
    }

    let move = input.move ? input.move.clone() : new T.Vector3();
    move.y = 0;
    if (move.lengthSq() > 1) move.normalize();

    if (input.jumpPressed) {
      if (this.grounded) {
        this.velocity.y = 9.35;
        this.grounded = false;
        this.groundCollider = null;
        this.jumpsUsed = 1;
        this.pounding = false;
        events.push({ type: 'jump' });
      } else if (this.jumpsUsed < 2) {
        this.velocity.y = 8.65;
        this.jumpsUsed = 2;
        this.flipAngle = 0;
        this.groundCollider = null;
        events.push({ type: 'doubleJump' });
      }
    }

    if (input.dashPressed && this.dashCooldown <= 0) {
      if (move.lengthSq() > 0.001) this.dashDirection.copy(move).normalize();
      else this.dashDirection.copy(this.facing);
      this.dashDirection.y = 0;
      if (this.dashDirection.lengthSq() < 0.001) this.dashDirection.set(0, 0, -1);
      this.dashDirection.normalize();
      this.velocity.x = this.dashDirection.x * 13.2;
      this.velocity.z = this.dashDirection.z * 13.2;
      this.dashTimer = 0.22;
      this.dashCooldown = 0.66;
      events.push({ type: 'dash' });
    }

    if (input.poundPressed && !this.grounded && !this.pounding) {
      this.pounding = true;
      this.velocity.y = -23;
      this.velocity.x *= 0.45;
      this.velocity.z *= 0.45;
      events.push({ type: 'poundStart' });
    }

    if (move.lengthSq() > 0.001) {
      this.facing.lerp(move, Math.min(1, safeDt * 12)).normalize();
      this.yaw = Math.atan2(this.facing.x, this.facing.z);
    }
    this.root.rotation.y = this.yaw;

    if (this.dashTimer > 0) {
      this.dashTimer = Math.max(0, this.dashTimer - safeDt);
    } else {
      const terrainSpeed = level.getMoveMultiplier ? level.getMoveMultiplier(this.root.position.x, this.root.position.z) : 1;
      const targetX = move.x * (this.stunTime > 0 ? 0 : 6.8 * terrainSpeed);
      const targetZ = move.z * (this.stunTime > 0 ? 0 : 6.8 * terrainSpeed);
      const response = this.grounded ? 28 : 12;
      this.velocity.x = T.MathUtils.damp(this.velocity.x, targetX, response, safeDt);
      this.velocity.z = T.MathUtils.damp(this.velocity.z, targetZ, response, safeDt);
    }

    const oldGrounded = this.grounded;
    const horizontalLength = Math.hypot(this.velocity.x, this.velocity.z);
    const steps = Math.max(1, Math.ceil(horizontalLength * safeDt / (this.radius * 0.55)));
    const stepX = (this.velocity.x * safeDt) / steps;
    const stepZ = (this.velocity.z * safeDt) / steps;
    for (let i = 0; i < steps; i += 1) {
      this.#resolveHorizontal(stepX, 'x', level);
      this.#resolveHorizontal(stepZ, 'z', level);
    }

    const previousY = this.root.position.y;
    if (!this.grounded) this.velocity.y -= 25 * safeDt;
    const nextY = this.root.position.y + this.velocity.y * safeDt;
    let landing = null;

    if (this.velocity.y <= 0) {
      let highest = -Infinity;
      for (const collider of level.colliders) {
        if (!collider.enabled) continue;
        if (!this.#overlapsHorizontal(collider)) continue;
        const top = collider.maxY;
        if (previousY >= top - 0.075 && nextY <= top + 0.015 && top > highest) {
          highest = top;
          landing = collider;
        }
      }
      if (landing) {
        this.root.position.y = landing.maxY;
        this.velocity.y = 0;
        this.grounded = true;
        this.groundCollider = landing;
        this.jumpsUsed = 0;
        if (landing.bounce) {
          this.velocity.y = landing.bounce;
          this.grounded = false;
          this.groundCollider = null;
          this.jumpsUsed = 1;
          events.push({ type: 'trampoline' });
        }
        if (this.pounding) {
          this.pounding = false;
          events.push({ type: 'poundImpact' });
        }
        if (!oldGrounded) events.push({ type: 'land' });
      } else {
        this.root.position.y = nextY;
        this.grounded = false;
        this.groundCollider = null;
      }
    } else {
      let ceiling = null;
      for (const collider of level.colliders) {
        if (!collider.enabled || !this.#overlapsHorizontal(collider)) continue;
        const bottom = collider.minY;
        if (previousY + this.height <= bottom + 0.025 && nextY + this.height >= bottom) {
          if (!ceiling || bottom < ceiling.minY) ceiling = collider;
        }
      }
      if (ceiling) {
        this.root.position.y = ceiling.minY - this.height;
        this.velocity.y = 0;
      } else {
        this.root.position.y = nextY;
      }
      this.grounded = false;
      this.groundCollider = null;
    }

    if (!this.grounded && this.jumpsUsed === 0 && this.velocity.y < -0.5) this.jumpsUsed = 1;
    if (this.jumpsUsed >= 2 && !this.grounded) this.flipAngle += safeDt * 13.8;
    else if (this.grounded) this.flipAngle = 0;

    if (this.root.position.y < -14) {
      this.respawn(false);
      events.push({ type: 'fell' });
    }

    this.#animate(safeDt, horizontalLength);
    return events;
  }

  #overlapsHorizontal(collider) {
    const p = this.root.position;
    return p.x + this.radius > collider.minX + 0.015
      && p.x - this.radius < collider.maxX - 0.015
      && p.z + this.radius > collider.minZ + 0.015
      && p.z - this.radius < collider.maxZ - 0.015;
  }

  #resolveHorizontal(amount, axis, level) {
    if (Math.abs(amount) < 1e-7) return;
    const p = this.root.position;
    const original = axis === 'x' ? p.x : p.z;
    const candidate = original + amount;
    if (axis === 'x') p.x = candidate;
    else p.z = candidate;

    for (const collider of level.colliders) {
      if (!collider.enabled) continue;
      const feet = p.y;
      const overlapsOther = axis === 'x'
        ? p.z + this.radius > collider.minZ + 0.01 && p.z - this.radius < collider.maxZ - 0.01
        : p.x + this.radius > collider.minX + 0.01 && p.x - this.radius < collider.maxX - 0.01;
      if (!overlapsOther) continue;
      const overlapsCandidate = p.x + this.radius > collider.minX + 0.01
        && p.x - this.radius < collider.maxX - 0.01
        && p.z + this.radius > collider.minZ + 0.01
        && p.z - this.radius < collider.maxZ - 0.01;
      if (!overlapsCandidate) continue;
      const stepHeight = collider.maxY - feet;
      if (this.grounded && stepHeight > 0.025 && stepHeight <= 0.26) {
        p.y = collider.maxY;
        this.groundCollider = collider;
        this.velocity.y = 0;
        continue;
      }
      if (!(feet < collider.maxY - 0.025 && feet + this.height > collider.minY + 0.025)) continue;
      const low = axis === 'x' ? collider.minX : collider.minZ;
      const high = axis === 'x' ? collider.maxX : collider.maxZ;
      const current = axis === 'x' ? p.x : p.z;
      const before = original;
      if (amount > 0) {
        if (before + this.radius <= low + 0.06 || current < high) {
          if (current + this.radius > low) {
            if (axis === 'x') p.x = low - this.radius - 0.006;
            else p.z = low - this.radius - 0.006;
          }
        }
      } else if (before - this.radius >= high - 0.06 || current > low) {
        if (current - this.radius < high) {
          if (axis === 'x') p.x = high + this.radius + 0.006;
          else p.z = high + this.radius + 0.006;
        }
      }
      if (axis === 'x') this.velocity.x = 0;
      else this.velocity.z = 0;
    }
  }

  #animate(dt, speed) {
    const time = this.updateTime;
    const parts = this.parts;
    const moving = speed > 0.7 && this.grounded;
    const stride = moving ? Math.sin(time * 12.5) : Math.sin(time * 2.4) * 0.06;
    const amount = moving ? Math.min(1, speed / 6.4) : 0;
    parts.armL.rotation.x = moving ? stride * 0.64 : Math.sin(time * 2.4) * 0.035;
    parts.armR.rotation.x = moving ? -stride * 0.64 : Math.sin(time * 2.4 + 0.8) * 0.035;
    parts.legL.rotation.x = moving ? -stride * 0.72 : 0;
    parts.legR.rotation.x = moving ? stride * 0.72 : 0;
    const bob = moving ? Math.abs(Math.sin(time * 12.5)) * 0.07 * amount : Math.sin(time * 2.4) * 0.018;
    this.visual.position.y = this.grounded ? bob : 0;
    this.visual.scale.set(1, 1, 1);
    if (this.pounding) {
      this.visual.rotation.x = -0.16;
      this.visual.scale.set(1.08, 0.91, 1.06);
    } else if (!this.grounded && this.jumpsUsed >= 2) {
      this.visual.rotation.x = this.flipAngle % (Math.PI * 2);
    } else if (!this.grounded && this.velocity.y < -4) {
      this.visual.rotation.x = -0.12;
    } else {
      this.visual.rotation.x = 0;
    }
    this.visual.rotation.z = this.dashTimer > 0 ? -0.12 : moving ? -this.velocity.x * 0.012 : 0;
    if (this.invulnerability > 0) this.root.visible = Math.floor(this.updateTime * 16) % 2 === 0;
    else this.root.visible = true;
  }
}
