/*! PatyHub visual adaptation of Open Ultron (pinned commit b17508f0b3a995313b14b2f9684f09e6c69dfcac). Changes: offline assets, local state, reduced resource use.
Ultron (Open Ultron)
Copyright 2026 Nitish (https://github.com/codeWithNitish01)

This software is a derivative work based on OpenJarvis
(https://github.com/open-jarvis/OpenJarvis), used under the Apache License,
Version 2.0. The Apache License and the original copyright notices are retained
in the LICENSE file, as required.

OpenJarvis
Copyright The OpenJarvis Authors and contributors.
Developed at Hazy Research and the Scaling Intelligence Lab, Stanford University.
Authors: Jon Saad-Falcon, Avanika Narayan, Robby Manihani, Tanvir Bhathal,
Herumb Shandilya, Hakki Orhun Akengin, Gabriel Bo, Andrew Park, Matthew Hart,
Caia Costello, Chuan Li, Christopher Re and Azalia Mirhoseini.
Paper: "OpenJarvis: Personal AI, On Personal Devices", arXiv:2605.17172.

Open Ultron is an independent project and is not affiliated with or endorsed
by the OpenJarvis authors or Stanford University.

The humanoid look (frontend/public/sentinel) is built on the "Lee Perry-Smith"
head scan by Lee Perry-Smith (Infinite Realities), licensed under Creative
Commons Attribution 3.0 (https://creativecommons.org/licenses/by/3.0/), loaded
from the three.js examples; it is reshaped into a featureless form.
three.js is (c) the three.js authors, MIT License.

Voice identification uses the WeSpeaker ResNet34 speaker model trained on
VoxCeleb (https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM),
by the WeSpeaker authors (https://github.com/wenet-e2e/wespeaker), licensed
under Creative Commons Attribution 4.0
(https://creativecommons.org/licenses/by/4.0/). It is downloaded at first run
and used unmodified.

                                 Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

   TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

   1. Definitions.

      "License" shall mean the terms and conditions for use, reproduction,
      and distribution as defined by Sections 1 through 9 of this document.

      "Licensor" shall mean the copyright owner or entity authorized by
      the copyright owner that is granting the License.

      "Legal Entity" shall mean the union of the acting entity and all
      other entities that control, are controlled by, or are under common
      control with that entity. For the purposes of this definition,
      "control" means (i) the power, direct or indirect, to cause the
      direction or management of such entity, whether by contract or
      otherwise, or (ii) ownership of fifty percent (50%) or more of the
      outstanding shares, or (iii) beneficial ownership of such entity.

      "You" (or "Your") shall mean an individual or Legal Entity
      exercising permissions granted by this License.

      "Source" form shall mean the preferred form for making modifications,
      including but not limited to software source code, documentation
      source, and configuration files.

      "Object" form shall mean any form resulting from mechanical
      transformation or translation of a Source form, including but
      not limited to compiled object code, generated documentation,
      and conversions to other media types.

      "Work" shall mean the work of authorship, whether in Source or
      Object form, made available under the License, as indicated by a
      copyright notice that is included in or attached to the work
      (an example is provided in the Appendix below).

      "Derivative Works" shall mean any work, whether in Source or Object
      form, that is based on (or derived from) the Work and for which the
      editorial revisions, annotations, elaborations, or other modifications
      represent, as a whole, an original work of authorship. For the purposes
      of this License, Derivative Works shall not include works that remain
      separable from, or merely link (or bind by name) to the interfaces of,
      the Work and Derivative Works thereof.

      "Contribution" shall mean any work of authorship, including
      the original version of the Work and any modifications or additions
      to that Work or Derivative Works thereof, that is intentionally
      submitted to the Licensor for inclusion in the Work by the copyright owner
      or by an individual or Legal Entity authorized to submit on behalf of
      the copyright owner. For the purposes of this definition, "submitted"
      means any form of electronic, verbal, or written communication sent
      to the Licensor or its representatives, including but not limited to
      communication on electronic mailing lists, source code control systems,
      and issue tracking systems that are managed by, or on behalf of, the
      Licensor for the purpose of discussing and improving the Work, but
      excluding communication that is conspicuously marked or otherwise
      designated in writing by the copyright owner as "Not a Contribution."

      "Contributor" shall mean Licensor and any individual or Legal Entity
      on behalf of whom a Contribution has been received by the Licensor and
      subsequently incorporated within the Work.

   2. Grant of Copyright License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      copyright license to reproduce, prepare Derivative Works of,
      publicly display, publicly perform, sublicense, and distribute the
      Work and such Derivative Works in Source or Object form.

   3. Grant of Patent License. Subject to the terms and conditions of
      this License, each Contributor hereby grants to You a perpetual,
      worldwide, non-exclusive, no-charge, royalty-free, irrevocable
      (except as stated in this section) patent license to make, have made,
      use, offer to sell, sell, import, and otherwise transfer the Work,
      where such license applies only to those patent claims licensable
      by such Contributor that are necessarily infringed by their
      Contribution(s) alone or by combination of their Contribution(s)
      with the Work to which such Contribution(s) was submitted. If You
      institute patent litigation against any entity (including a
      cross-claim or counterclaim in a lawsuit) alleging that the Work
      or a Contribution incorporated within the Work constitutes direct
      or contributory patent infringement, then any patent licenses
      granted to You under this License for that Work shall terminate
      as of the date such litigation is filed.

   4. Redistribution. You may reproduce and distribute copies of the
      Work or Derivative Works thereof in any medium, with or without
      modifications, and in Source or Object form, provided that You
      meet the following conditions:

      (a) You must give any other recipients of the Work or
          Derivative Works a copy of this License; and

      (b) You must cause any modified files to carry prominent notices
          stating that You changed the files; and

      (c) You must retain, in the Source form of any Derivative Works
          that You distribute, all copyright, patent, trademark, and
          attribution notices from the Source form of the Work,
          excluding those notices that do not pertain to any part of
          the Derivative Works; and

      (d) If the Work includes a "NOTICE" text file as part of its
          distribution, then any Derivative Works that You distribute must
          include a readable copy of the attribution notices contained
          within such NOTICE file, excluding any notices that do not
          pertain to any part of the Derivative Works, in at least one
          of the following places: within a NOTICE text file distributed
          as part of the Derivative Works; within the Source form or
          documentation, if provided along with the Derivative Works; or,
          within a display generated by the Derivative Works, if and
          wherever such third-party notices normally appear. The contents
          of the NOTICE file are for informational purposes only and
          do not modify the License. You may add Your own attribution
          notices within Derivative Works that You distribute, alongside
          or as an addendum to the NOTICE text from the Work, provided
          that such additional attribution notices cannot be construed
          as modifying the License.

      You may add Your own copyright statement to Your modifications and
      may provide additional or different license terms and conditions
      for use, reproduction, or distribution of Your modifications, or
      for any such Derivative Works as a whole, provided Your use,
      reproduction, and distribution of the Work otherwise complies with
      the conditions stated in this License.

   5. Submission of Contributions. Unless You explicitly state otherwise,
      any Contribution intentionally submitted for inclusion in the Work
      by You to the Licensor shall be under the terms and conditions of
      this License, without any additional terms or conditions.
      Notwithstanding the above, nothing herein shall supersede or modify
      the terms of any separate license agreement you may have executed
      with Licensor regarding such Contributions.

   6. Trademarks. This License does not grant permission to use the trade
      names, trademarks, service marks, or product names of the Licensor,
      except as required for reasonable and customary use in describing the
      origin of the Work and reproducing the content of the NOTICE file.

   7. Disclaimer of Warranty. Unless required by applicable law or
      agreed to in writing, Licensor provides the Work (and each
      Contributor provides its Contributions) on an "AS IS" BASIS,
      WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
      implied, including, without limitation, any warranties or conditions
      of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A
      PARTICULAR PURPOSE. You are solely responsible for determining the
      appropriateness of using or redistributing the Work and assume any
      risks associated with Your exercise of permissions under this License.

   8. Limitation of Liability. In no event and under no legal theory,
      whether in tort (including negligence), contract, or otherwise,
      unless required by applicable law (such as deliberate and grossly
      negligent acts) or agreed to in writing, shall any Contributor be
      liable to You for damages, including any direct, indirect, special,
      incidental, or consequential damages of any character arising as a
      result of this License or out of the use or inability to use the
      Work (including but not limited to damages for loss of goodwill,
      work stoppage, computer failure or malfunction, or any and all
      other commercial damages or losses), even if such Contributor
      has been advised of the possibility of such damages.

   9. Accepting Warranty or Additional Liability. While redistributing
      the Work or Derivative Works thereof, You may choose to offer,
      and charge a fee for, acceptance of support, warranty, indemnity,
      or other liability obligations and/or rights consistent with this
      License. However, in accepting such obligations, You may act only
      on Your own behalf and on Your sole responsibility, not on behalf
      of any other Contributor, and only if You agree to indemnify,
      defend, and hold each Contributor harmless for any liability
      incurred by, or claims asserted against, such Contributor by reason
      of your accepting any such warranty or additional liability.

   END OF TERMS AND CONDITIONS

   Copyright 2025 The OpenJarvis Authors

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.

*/
(()=>{var st=["morph","ring","spin","flow","fire","pulse","heat","ember","ripple","glitch","bright","core","effort","energy","flush","scatter"],q=Object.fromEntries(st.map((o,a)=>[o,a])),X={idle:[0,0,.35,.1,.1,.5,0,0,0,0,.85,.15,0,.05,0,0],wake:[.04,0,.7,.2,.35,1,.15,0,.3,0,1.15,.45,0,.6,1,0],listen:[.08,0,.45,.2,.2,.8,.05,0,1,0,1,.3,0,.2,0,.12],easy:[.4,0,.6,.35,.25,1,.12,0,0,0,1,.35,1,.3,0,0],normal:[.7,0,1,.6,.5,1.6,.35,.15,0,0,1.1,.5,2,.55,0,0],hard:[1,0,2,1.1,.97,2.8,.95,1,0,0,1.3,1,3,.8,0,0],tool:[.35,.9,1.2,.8,.45,2,.35,0,0,0,1.1,.55,0,.45,0,0],speak:[.62,0,.8,.5,.6,1.6,.3,.1,0,0,1.15,.6,0,.6,0,0],success:[.04,0,.6,.3,.3,1,.2,0,0,0,1.3,.7,0,.8,.6,0],error:[.2,0,.2,.1,.05,.3,0,0,0,1,.7,.1,0,0,0,1]};var Y=class{constructor(a=.32){this.tau=a}v=Float32Array.from(X.idle);step(a,t){let e=X[a],r=1-Math.exp(-Math.max(0,Math.min(t,.25))/this.tau);for(let s=0;s<this.v.length;s++)this.v[s]+=(e[s]-this.v[s])*r;return this.v}get(a){return this.v[q[a]]}};var it=[["idle",2.6],["wake",1.6],["listen",2.6],["easy",2.4],["normal",2.4],["hard",3.2],["tool",2.6],["speak",3],["success",1.8],["error",2]],Mt=it.reduce((o,[,a])=>o+a,0);var I=Math.PI*2,$=24.2,ut=288e3/(1080*1080),ct=12e3/(1080*1080),ht=`#version 300 es
precision highp float;
layout(location=0) in vec4 a0;
layout(location=1) in vec4 a1;
layout(location=2) in vec4 a2;
uniform int uKind;            // 0 grains, 1 dust, 2 embers
uniform float uTh, uPhi, uYaw, uPitch, uRingAng, uSwirl, uTime, uVl, uAmp, uWk, uBreathe;
uniform float uMorph, uRing, uHeat, uBright, uRipple, uScatter, uEnergy, uFlush, uEmber, uEmberPhase;
uniform float uR, uGain, uPS;
uniform vec2 uC, uRes;
out vec4 vW;

const float TAU = 6.28318530718;
const float PI = 3.14159265359;

float sstep(float x) { x = clamp(x, 0.0, 1.0); return x * x * x * (x * (6.0 * x - 15.0) + 10.0); }

vec3 rot(vec3 p, float yaw, float pitch) {
  float x1 = p.x * cos(yaw) + p.z * sin(yaw);
  float z1 = -p.x * sin(yaw) + p.z * cos(yaw);
  float y2 = p.y * cos(pitch) - z1 * sin(pitch);
  float z2 = p.y * sin(pitch) + z1 * cos(pitch);
  return vec3(x1, y2, z2);
}

// coherent fold: flatten into a sail, twist, curl into a crescent, sweep
vec3 warp(vec3 p, float phi, float T, float th) {
  float ax = cos(th * 2.0 + 0.6), az = sin(th * 2.0 + 0.6);
  float d = p.x * ax + p.z * az;
  float k = 1.0 - 0.5 * T;
  float x = p.x - d * ax * (1.0 - k), y = p.y, z = p.z - d * az * (1.0 - k);
  float a = T * (2.6 * y + 1.1 * sin(phi + 1.8 * x));
  float ca = cos(a), sa = sin(a);
  float x2 = x * ca + z * sa; z = -x * sa + z * ca; x = x2;
  float b = T * (1.5 * sin(phi + 1.4 * y) + 0.9 * x);
  float cb = cos(b), sb = sin(b);
  x2 = x * cb - y * sb; y = x * sb + y * cb; x = x2;
  x = x + T * 0.42 * sin(1.3 * y + phi + 0.7 * z);
  y = y + T * 0.22 * sin(1.1 * z - phi + x);
  z = z + T * 0.42 * sin(1.2 * x + phi * 2.0 + 0.5);
  return vec3(x, y, z);
}

vec3 scatterf(vec3 p, float phi, float s) {
  float dx = sin(3.1 * p.y + 1.7 * p.z + phi) + 0.5 * sin(7.3 * p.z - 5.1 * p.x + 2.0 * phi);
  float dy = sin(2.7 * p.z + 2.3 * p.x - phi) + 0.5 * sin(6.7 * p.x + 4.3 * p.y - phi);
  float dz = sin(3.3 * p.x + 1.9 * p.y + 0.5 * phi) + 0.5 * sin(5.9 * p.y - 6.1 * p.z + phi);
  return p + s * 0.22 * vec3(dx, dy, dz);
}

void place(vec3 P, float w) {
  float pp = 3.4 / (3.4 - P.z);
  vec2 s = uC + P.xy * uR * pp;
  gl_Position = vec4(s.x / uRes.x * 2.0 - 1.0, 1.0 - s.y / uRes.y * 2.0, 0.0, 1.0);
  gl_PointSize = uPS;
  if (w <= 0.0) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}

void main() {
  float th = uTh;
  if (uKind == 1) {               // drifting dust inside the cloud
    float dr = a0.x, dth = a0.y, dph = a0.z, dsp = a0.w;
    float ph = dph + dsp * th * 2.0;
    vec3 P = rot(vec3(dr * sin(dth) * cos(ph), dr * cos(dth), dr * sin(dth) * sin(ph)), uYaw, uPitch);
    float w = (0.12 + 0.12 * uAmp) * uBright * uGain;
    vW = vec4(w, 0.0, 0.0, 0.0);
    place(P, w);
    return;
  }
  if (uKind == 2) {               // embers flung out of a molten core
    float dth = a0.y, dph = a0.z, eph = a1.x, ereach = a1.y;
    float u = fract(eph + uEmberPhase);
    float er = 0.2 + u * ereach * (0.55 + 0.35 * uEmber);
    vec3 P = rot(vec3(sin(dth) * cos(dph) * er, cos(dth) * er - u * u * 0.25, sin(dth) * sin(dph) * er), uYaw * 0.5, uPitch);
    float w = uEmber * pow(4.0 * u * (1.0 - u), 1.2) * pow(1.0 - u, 0.5) * 0.9 * uGain;
    vW = vec4(w, 0.0, 0.0, 0.0);
    place(P, w);
    return;
  }
  vec3 bd = a0.xyz;
  float bdep = a0.w, pbright = a1.x, lag = a1.y, lagw = a1.z, s0 = a1.w;
  float even = a2.x, rdelay = a2.y, vv = a2.z, uu = a2.w;
  float T = uMorph;
  float ripple = uRipple * (0.25 + uVl);
  float nzb = 0.10 * sin(2.1 * bd.x + 1.3 * bd.y + th * 3.0) * cos(1.7 * bd.z - 2.0 * th * 3.0)
    + 0.065 * sin(3.3 * bd.y - 2.2 * bd.z + 2.0 * th * 4.0 + 1.0)
    + 0.045 * sin(4.1 * bd.z + 2.7 * bd.x - 3.0 * th * 3.0)
    + 0.10 * (1.0 - 0.6 * T) * cos(5.0 * atan(bd.z, bd.x) + 2.0 * th + 1.3 * bd.y) * (1.0 - bd.y * bd.y)
    + 0.04 * (1.0 - 0.6 * T) * cos(3.0 * acos(clamp(bd.y, -1.0, 1.0)) - th)
    + ripple * 0.05 * sin(6.0 * bd.y + 4.0 * bd.x + uTime * 9.0)
    + ripple * 0.03 * sin(8.0 * bd.z - 5.0 * bd.y - uTime * 12.0);
  if (uWk >= 0.0) nzb += 0.12 * sin(PI * uWk) * sin(10.0 * bd.y - uWk * 20.0);
  float br = 0.86 * (1.0 + nzb + 0.02 * uBreathe + 0.06 * uAmp) * (1.0 - bdep);
  vec3 p = bd * br;
  float phi = uPhi - lag * (0.12 + 0.55 * T);       // lagging grains trail behind as streaks
  p = warp(p, phi, T * (0.85 + 0.3 * lagw), th);
  if (uScatter > 0.001) p = scatterf(p, uPhi, uScatter * (0.45 + 0.9 * lagw));
  // tool: the dust gathers into two counter-rotating gyroscope rings
  float ri = sstep(uRing * 1.5 - rdelay * 0.5);
  if (uRing > 0.001) {
    float ang = TAU * s0 + uRingAng * (even > 0.5 ? 1.0 : -1.0) - lag * 0.6;
    float rr = 1.08 + 0.035 * vv;
    vec3 g = even > 0.5 ? vec3(rr * cos(ang), 0.025 * uu, rr * sin(ang)) : vec3(rr * cos(ang), rr * sin(ang), 0.025 * uu);
    p = mix(p, g, ri);
  }
  vec3 P = rot(p, uYaw, uPitch);
  float depth = clamp((P.z + 1.2) / 2.4, 0.0, 1.0);
  // light from the upper left: warm lit side, crimson rim on the shadow side
  vec3 n = rot(bd, uYaw, uPitch);
  float lit = clamp(-0.55 * n.x - 0.5 * n.y + 0.67 * n.z, 0.0, 1.0);
  float shadow = clamp(0.6 * n.x + 0.45 * n.y - 0.2 * n.z, 0.0, 1.0) * pow(1.0 - abs(n.z), 1.5);
  float solid = 1.0 - 0.65 * T;
  float w = (0.05 + 0.75 * pow(lit, 1.4) * solid + 0.35 * depth * depth * (1.0 - solid)) * (0.55 + 0.45 * pbright);
  w *= (1.0 - 0.55 * lag * T) * uBright * (1.0 + 0.5 * uAmp + 0.35 * uHeat) * 0.62;
  // amber swirl through the core as Ultron works, or a flush over the whole surface
  float en = uEnergy * (1.0 + 0.8 * uAmp);
  float r_ = length(P.xy), a_ = atan(P.y, P.x);
  float arms = 0.5 + 0.5 * cos(2.0 * a_ + 5.5 * r_ - TAU * uSwirl + 0.8 * sin(3.0 * r_ - th));
  float ew = en * exp(-pow(r_ / (0.62 + 0.18 * T), 2.0)) * arms * arms * arms * (0.35 + 0.65 * depth);
  ew += uFlush * (0.25 + 0.75 * lit) * (0.5 + 0.5 * sin(4.0 * bd.y - 3.0 * bd.x + 6.0 * th));
  ew *= (0.55 + 0.45 * pbright) * 1.6 * (1.0 - 0.4 * lag * T);
  float rim = (shadow * 0.55 + 0.25 * pow(1.0 - abs(n.z), 5.0)) * (1.0 - ri) * (1.0 + 1.5 * ripple) * 0.5;
  vW = vec4(w, 0.0, rim, ew) * uGain;
  place(P, 1.0);
}`,tt=`#version 300 es
precision highp float;
in vec4 vW;
out vec4 o;
void main() { o = vW; }`,lt=`#version 300 es
precision highp float;
layout(location=0) in vec4 a;
uniform vec2 uRes;
uniform float uPS;
out vec4 vW;
void main() {
  gl_Position = vec4(a.x / uRes.x * 2.0 - 1.0, 1.0 - a.y / uRes.y * 2.0, 0.0, 1.0);
  gl_PointSize = uPS;
  vW = vec4(a.z, a.w, 0.0, 0.0);
}`,J=`#version 300 es
out vec2 vUv;
void main() {
  vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  vUv = p;
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`,pt=`#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uT;
out vec4 o;
void main() { o = texture(uT, vUv); }`,mt=`#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uT;
uniform vec2 uDir;     // one texel step along the blur axis
uniform float uSigma;  // in texels
out vec4 o;
void main() {
  float step = max(1.0, uSigma / 3.0);
  vec4 acc = vec4(0.0);
  float tot = 0.0;
  for (int i = -7; i <= 7; i++) {
    float x = float(i) * step;
    float w = exp(-0.5 * x * x / (uSigma * uSigma));
    acc += texture(uT, vUv + uDir * x) * w;
    tot += w;
  }
  o = acc / tot;
}`,ft=`#version 300 es
precision highp float;
uniform sampler2D uA, uM, uW;
uniform vec2 uRes, uC;
uniform float uR, uSC, uHeat, uCore, uBreathe, uAmp, uGlitch, uTime, uWakeU, uDoneU;
uniform vec2 uHue;     // cos / sin of the hue turn toward the accent colour
out vec4 o;

vec3 ramp(float v) {
  const vec3 c0 = vec3(0.0), c1 = vec3(70.0, 3.0, 6.0), c2 = vec3(190.0, 16.0, 18.0),
             c3 = vec3(255.0, 60.0, 40.0), c4 = vec3(255.0, 150.0, 110.0), c5 = vec3(255.0, 238.0, 228.0);
  if (v < 0.18) return mix(c0, c1, v / 0.18);
  if (v < 0.42) return mix(c1, c2, (v - 0.18) / 0.24);
  if (v < 0.68) return mix(c2, c3, (v - 0.42) / 0.26);
  if (v < 0.86) return mix(c3, c4, (v - 0.68) / 0.18);
  return mix(c4, c5, clamp((v - 0.86) / 0.14, 0.0, 1.0));
}

float sstep(float x) { x = clamp(x, 0.0, 1.0); return x * x * x * (x * (6.0 * x - 15.0) + 10.0); }

float shockAt(float d, float imp, float strength) {
  if (imp < 0.0 || imp > 1.0) return 0.0;
  float rad = (1.0 + 1.4 * sstep(imp)) * uR;
  float dd = d - rad;
  float wdt = 6.0 * uSC + 20.0 * uSC * imp;
  return strength * pow(1.0 - imp, 1.5) * exp(-(dd / wdt) * (dd / wdt));
}

// p in top-left pixel coordinates
vec3 colorAt(vec2 p) {
  vec2 uv = vec2(p.x, uRes.y - p.y) / uRes;
  vec4 A = texture(uA, uv), M = texture(uM, uv), W = texture(uW, uv);
  float I = 1.3 * A.r + 0.45 * M.r + 3.0 * A.g + 4.0 * M.g + 0.08 * (W.r + W.g);
  vec2 d = p - uC;
  float rr2 = dot(d, d) / (uR * uR);
  I += (0.12 + 0.6 * uCore + 0.06 * uBreathe) * exp(-rr2 / (0.010 + 0.008 * uHeat)) * 2.6;
  I += (0.2 + 0.4 * uCore) * exp(-rr2 / 0.35) * 0.9;
  float v = 1.0 - exp(-I * 0.55 * (1.0 + 1.3 * uHeat));
  vec3 rgb = ramp(v);
  float rimI = A.b * 1.4 + M.b * 3.0;
  rgb += (1.0 - exp(-rimI * 0.35)) * vec3(205.0, 18.0, 42.0);
  float eI = A.a * 2.2 + M.a * 1.8;
  rgb += (1.0 - exp(-eI * 0.45)) * vec3(255.0, 165.0, 55.0);
  rgb += (1.0 - exp(-eI * 0.10)) * vec3(120.0, 110.0, 80.0);
  float dist = sqrt(dot(d, d));
  rgb += (shockAt(dist, uWakeU, 1.0) + shockAt(dist, uDoneU, 1.3)) * vec3(255.0, 110.0, 90.0);
  float haze = exp(-rr2 / 2.4);
  rgb += vec3(28.0 * haze * (1.0 + 0.6 * uAmp + 0.8 * uHeat), 2.0 * haze + 6.0 * uHeat * haze, 4.0 * haze);
  return rgb;
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y);
  vec3 rgb;
  float gl = uGlitch;
  if (gl > 0.01) {
    // error: glitch bands, colour split, flicker
    float shift = (sin(p.y / (37.0 * uSC) + uTime * 5.0) * 0.6 + sin(p.y / (11.0 * uSC) - uTime * 3.0) * 0.4) * 10.0 * uSC * gl;
    vec2 q = vec2(p.x + shift, p.y);
    rgb = colorAt(q);
    rgb.r = colorAt(q - vec2(floor(gl * 4.0 * uSC + 0.5), 0.0)).r;
    rgb *= 1.0 - gl * (0.22 + 0.06 * sin(uTime * 6.0));
    float grey = (rgb.r + rgb.g + rgb.b) / 3.0;
    rgb = rgb * (1.0 - 0.3 * gl) + grey * vec3(1.1, 0.35, 0.45) * 0.3 * gl;
  } else {
    rgb = colorAt(p);
  }
  vec3 c = clamp(rgb / 255.0, 0.0, 1.0);
  if (uHue.y != 0.0) {  // turn the hue toward the accent (YIQ rotation), keeping brightness
    mat3 toYiq = mat3(0.299, 0.596, 0.211, 0.587, -0.274, -0.523, 0.114, -0.322, 0.312);
    mat3 toRgb = mat3(1.0, 1.0, 1.0, 0.956, -0.272, -1.106, 0.621, -0.647, 1.703);
    vec3 yiq = toYiq * c;
    yiq.yz = vec2(yiq.y * uHue.x - yiq.z * uHue.y, yiq.y * uHue.y + yiq.z * uHue.x);
    c = clamp(toRgb * yiq, 0.0, 1.0);
  }
  float a = max(c.r, max(c.g, c.b));
  o = vec4(c, a);     // premultiplied: glow lies over the HUD
}`;function et(o){let a=o>>>0;return()=>{a=a+1831565813>>>0;let t=a;return t=Math.imul(t^t>>>15,t|1),t^=t+Math.imul(t^t>>>7,t|61),((t^t>>>14)>>>0)/4294967296}}function O(o){let a=Math.max(1e-9,o());return Math.sqrt(-2*Math.log(a))*Math.cos(I*o())}var rt=o=>(o=Math.min(1,Math.max(0,o)),o*o*o*(o*(6*o-15)+10));function at(o){let a=parseInt(o.replace("#","").slice(0,6),16),t=(a>>16&255)/255,e=(a>>8&255)/255,r=(a&255)/255,s=.596*t-.274*e-.322*r,n=.211*t-.523*e+.312*r;return Math.atan2(n,s)}var bt=at("#ff2a1f");function gt(o){let t=new Float32Array(690);for(let i=0;i<230;i++){let h=.25+.72*Math.pow(o(),.6),c=Math.acos(o()*2-1),p=o()*I;t.set([h*Math.sin(c)*Math.cos(p),h*Math.cos(c),h*Math.sin(c)*Math.sin(p)],i*3)}let e=new Set,r=[];for(let i=0;i<230;i++){let h=[];for(let c=0;c<230;c++)c!==i&&h.push([Math.hypot(t[c*3]-t[i*3],t[c*3+1]-t[i*3+1],t[c*3+2]-t[i*3+2]),c]);h.sort((c,p)=>c[0]-p[0]);for(let[c,p]of h.slice(0,3)){let f=Math.min(i,p)*230+Math.max(i,p);c<.45&&!e.has(f)&&(e.add(f),r.push(Math.min(i,p),Math.max(i,p)))}}let s=r.length/2,n=i=>Float32Array.from({length:s},i);return{NN:230,NE:s,pos:t,edges:Uint16Array.from(r),off:n(o),spd:n(()=>1+Math.floor(o()*3)),rank:n(o),bend:n(()=>O(o)*.18),dir:n(()=>o()<.5?0:1),seed:Float32Array.from({length:230},()=>o()*I),jit:Float32Array.from({length:690},()=>O(o))}}function dt(o,a,t,e,r){let s=o*Math.cos(e)+t*Math.sin(e),n=-o*Math.sin(e)+t*Math.cos(e);return[s,a*Math.cos(r)-n*Math.sin(r),a*Math.sin(r)+n*Math.cos(r)]}function vt(o,a,t,e,r,s){if(r<1e-4)return[o,a,t];let n=Math.cos(s*2+.6),i=Math.sin(s*2+.6),h=o*n+t*i,c=1-.5*r;o-=h*n*(1-c),t-=h*i*(1-c);let p=r*(2.6*a+1.1*Math.sin(e+1.8*o));[o,t]=[o*Math.cos(p)+t*Math.sin(p),-o*Math.sin(p)+t*Math.cos(p)];let f=r*(1.5*Math.sin(e+1.4*a)+.9*o);return[o,a]=[o*Math.cos(f)-a*Math.sin(f),o*Math.sin(f)+a*Math.cos(f)],o+=r*.42*Math.sin(1.3*a+e+.7*t),a+=r*.22*Math.sin(1.1*t-e+o),t+=r*.42*Math.sin(1.2*o+e*2+.5),[o,a,t]}function xt(o,a,t,e,r){let s=Math.sin(3.1*a+1.7*t+e)+.5*Math.sin(7.3*t-5.1*o+2*e),n=Math.sin(2.7*t+2.3*o-e)+.5*Math.sin(6.7*o+4.3*a-e),i=Math.sin(3.3*o+1.9*a+.5*e)+.5*Math.sin(5.9*a-6.1*t+e);return[o+r*.22*s,a+r*.22*n,t+r*.22*i]}var j=class o{gl;grainProg;pointProg;copyProg;blurProg;compProg;grainVao;dustVao;pointVao;quadVao;pointBuf;pointData=new Float32Array(4*12e4);nGrains;nDust;targets={};size=0;web=gt(et(7));uni=new Map;yaw=0;field=0;pulse=0;ringspin=0;swirl=0;lost=!1;static create(a,t=96e3){let e=r=>{let s=r.getContext("webgl2",{premultipliedAlpha:!0,alpha:!0,antialias:!1});return s&&s.getExtension("EXT_color_buffer_float")?s:null};try{let r=document.createElement("canvas");r.width=r.height=64;let s=e(r);if(!s)return null;let n=new o(r,s,64);n.target("probe",8,8),n.dispose(),s.getExtension("WEBGL_lose_context")?.loseContext();let i=e(a);return i?new o(a,i,t):null}catch(r){return console.warn("[ultron] neural orb unavailable:",r.message),null}}constructor(a,t,e){this.gl=t,a.addEventListener("webglcontextlost",()=>{this.lost=!0}),this.grainProg=this.program(ht,tt),this.pointProg=this.program(lt,tt),this.copyProg=this.program(J,pt),this.blurProg=this.program(J,mt),this.compProg=this.program(J,ft);let r=et(11);this.nGrains=e;let s=new Float32Array(e*12);for(let i=0;i<e;i++){let h=O(r),c=O(r),p=O(r),f=Math.hypot(h,c,p)||1;h/=f,c/=f,p/=f,s.set([h,c,p,Math.pow(r(),3)*.1,Math.pow(r(),2)*.9+.1,Math.pow(r(),3),r(),r(),i%2===0?1:0,r(),O(r),O(r)],i*12)}this.grainVao=this.vao(s,[4,4,4]),this.nDust=Math.round(e/24);let n=new Float32Array(this.nDust*12);for(let i=0;i<this.nDust;i++)n.set([Math.sqrt(r()),Math.acos(r()*2-1),r()*I,r()<.5?-1:1,r(),.6+r()*1.1,0,0,0,0,0,0],i*12);this.dustVao=this.vao(n,[4,4,4]),this.pointBuf=t.createBuffer(),this.pointVao=t.createVertexArray(),t.bindVertexArray(this.pointVao),t.bindBuffer(t.ARRAY_BUFFER,this.pointBuf),t.bufferData(t.ARRAY_BUFFER,this.pointData.byteLength,t.DYNAMIC_DRAW),t.enableVertexAttribArray(0),t.vertexAttribPointer(0,4,t.FLOAT,!1,16,0),this.quadVao=t.createVertexArray(),t.bindVertexArray(null)}get contextLost(){return this.lost||this.gl.isContextLost()}program(a,t){let e=this.gl,r=(n,i)=>{let h=e.createShader(n);if(e.shaderSource(h,i),e.compileShader(h),!e.getShaderParameter(h,e.COMPILE_STATUS))throw new Error(e.getShaderInfoLog(h)||"shader");return h},s=e.createProgram();if(e.attachShader(s,r(e.VERTEX_SHADER,a)),e.attachShader(s,r(e.FRAGMENT_SHADER,t)),e.linkProgram(s),!e.getProgramParameter(s,e.LINK_STATUS))throw new Error(e.getProgramInfoLog(s)||"link");return s}vao(a,t){let e=this.gl,r=e.createVertexArray();e.bindVertexArray(r);let s=e.createBuffer();e.bindBuffer(e.ARRAY_BUFFER,s),e.bufferData(e.ARRAY_BUFFER,a,e.STATIC_DRAW);let n=t.reduce((h,c)=>h+c,0)*4,i=0;return t.forEach((h,c)=>{e.enableVertexAttribArray(c),e.vertexAttribPointer(c,h,e.FLOAT,!1,n,i),i+=h*4}),e.bindVertexArray(null),r}u(a,t){let e=this.uni.get(a);return e||this.uni.set(a,e=new Map),e.has(t)||e.set(t,this.gl.getUniformLocation(a,t)),e.get(t)}set(a,t){let e=this.gl;for(let[r,s]of Object.entries(t)){let n=this.u(a,r);Array.isArray(s)?e.uniform2f(n,s[0],s[1]):e.uniform1f(n,s)}}target(a,t,e){let r=this.gl,s=this.targets[a];if(s&&s.w===t&&s.h===e)return s;s&&(r.deleteFramebuffer(s.fb),r.deleteTexture(s.tex));let n=r.createTexture();r.bindTexture(r.TEXTURE_2D,n),r.texImage2D(r.TEXTURE_2D,0,r.RGBA16F,t,e,0,r.RGBA,r.HALF_FLOAT,null),r.texParameteri(r.TEXTURE_2D,r.TEXTURE_MIN_FILTER,r.LINEAR),r.texParameteri(r.TEXTURE_2D,r.TEXTURE_MAG_FILTER,r.LINEAR),r.texParameteri(r.TEXTURE_2D,r.TEXTURE_WRAP_S,r.CLAMP_TO_EDGE),r.texParameteri(r.TEXTURE_2D,r.TEXTURE_WRAP_T,r.CLAMP_TO_EDGE);let i=r.createFramebuffer();if(r.bindFramebuffer(r.FRAMEBUFFER,i),r.framebufferTexture2D(r.FRAMEBUFFER,r.COLOR_ATTACHMENT0,r.TEXTURE_2D,n,0),r.checkFramebufferStatus(r.FRAMEBUFFER)!==r.FRAMEBUFFER_COMPLETE)throw new Error("float target unsupported");return this.targets[a]={fb:i,tex:n,w:t,h:e}}pass(a,t,e,r,s){let n=this.gl;n.bindFramebuffer(n.FRAMEBUFFER,e?e.fb:null),n.viewport(0,0,r,s),n.useProgram(a),n.activeTexture(n.TEXTURE0),n.bindTexture(n.TEXTURE_2D,t.tex),n.uniform1i(this.u(a,"uT"),0),n.bindVertexArray(this.quadVao),n.drawArrays(n.TRIANGLES,0,3)}blur(a,t,e,r){this.gl.useProgram(this.blurProg),this.set(this.blurProg,{uSigma:r,uDir:[1/a.w,0]}),this.pass(this.blurProg,a,t,t.w,t.h),this.set(this.blurProg,{uSigma:r,uDir:[0,1/a.h]}),this.pass(this.blurProg,t,e,e.w,e.h)}render(a){let t=this.gl;if(this.contextLost)return;let e=t.drawingBufferWidth;if(e<8)return;this.size=e;let r=e/1080,s=a.params,n=S=>s[q[S]],i=n("morph"),h=n("ring"),c=n("heat"),p=Math.min(Math.max(a.dt,0),.1);this.yaw+=n("spin")*.55*p,this.field+=n("flow")*.32*p,this.pulse+=n("pulse")*p,this.ringspin+=h*1.2*p,this.swirl+=n("spin")*.3*p;let f=a.t,D=I*f/$,P=Math.min(1,Math.max(0,a.amp)),K=Math.min(1,Math.max(0,a.listen)),W=Math.sin(10*D),k=a.sinceWake>=0&&a.sinceWake<=.6?a.sinceWake/.6:-1,H=k>=0?Math.sin(Math.PI*k)*.12:0,w=a.sinceDone,_=w>=0&&w<1.7?rt(w/.18)*Math.exp(-Math.max(0,w-.18)/.35):0,d=e*.24*(1+.02*W+.1*P+H+.04*c-.05*_),b=e/2,L=.42+.12*Math.sin(D),B=I*this.field,C=this.target("acc",e,e),x=Math.max(2,e>>1),v=Math.max(1,e>>2),V=this.target("half",x,x),F=this.target("halfTmp",x,x),z=this.target("halfBlur",x,x),u=this.target("quarter",v,v),l=this.target("quarterTmp",v,v),m=this.target("quarterBlur",v,v);t.bindFramebuffer(t.FRAMEBUFFER,C.fb),t.viewport(0,0,e,e),t.clearColor(0,0,0,0),t.clear(t.COLOR_BUFFER_BIT),t.enable(t.BLEND),t.blendFunc(t.ONE,t.ONE);let g=this.grainProg;t.useProgram(g),this.set(g,{uTh:D,uPhi:B,uYaw:this.yaw,uPitch:L,uRingAng:this.ringspin*I,uSwirl:this.swirl,uTime:f,uVl:K,uAmp:P,uWk:k,uBreathe:W,uMorph:i,uRing:h,uHeat:c,uBright:n("bright"),uRipple:n("ripple"),uScatter:n("scatter"),uEnergy:n("energy"),uFlush:n("flush"),uEmber:n("ember"),uEmberPhase:16*f/$,uR:d,uPS:1,uC:[b,b],uRes:[e,e],uGain:ut/(this.nGrains/(e*e))}),t.uniform1i(this.u(g,"uKind"),0),t.bindVertexArray(this.grainVao),t.drawArrays(t.POINTS,0,this.nGrains),t.bindVertexArray(this.dustVao),t.uniform1i(this.u(g,"uKind"),1),this.set(g,{uGain:ct/(this.nDust/(e*e))}),t.drawArrays(t.POINTS,0,this.nDust),n("ember")>.01&&(t.uniform1i(this.u(g,"uKind"),2),this.set(g,{uGain:Math.sqrt(12e3/this.nDust)}),t.drawArrays(t.POINTS,0,this.nDust));let M=this.buildWeb(a,{th:D,phi:B,pitch:L,R:d,C:b,S:e,amp:P,flash:_,morph:i,ring:h,heat:c});M>0&&(t.useProgram(this.pointProg),this.set(this.pointProg,{uRes:[e,e],uPS:1}),t.bindVertexArray(this.pointVao),t.bindBuffer(t.ARRAY_BUFFER,this.pointBuf),t.bufferSubData(t.ARRAY_BUFFER,0,this.pointData,0,M*4),t.drawArrays(t.POINTS,0,M)),t.disable(t.BLEND),this.pass(this.copyProg,C,V,x,x),this.blur(V,F,z,5.5*r/2),this.pass(this.copyProg,V,u,v,v),this.blur(u,l,m,10*r);let y=this.compProg;t.bindFramebuffer(t.FRAMEBUFFER,null),t.viewport(0,0,e,e),t.useProgram(y);let U=(S,G,E)=>{t.activeTexture(t.TEXTURE0+S),t.bindTexture(t.TEXTURE_2D,G.tex),t.uniform1i(this.u(y,E),S)};U(0,C,"uA"),U(1,z,"uM"),U(2,m,"uW");let A=at(a.accent)-bt,N=Math.abs(Math.atan2(Math.sin(A),Math.cos(A)))<.05;this.set(y,{uRes:[e,e],uC:[b,b],uR:d,uSC:r,uHeat:c,uBreathe:W,uAmp:P,uCore:n("core")+1.4*P+2.5*_,uGlitch:n("glitch"),uTime:f,uWakeU:a.sinceWake>=0&&a.sinceWake<=.9?a.sinceWake/.9:-1,uDoneU:w>=0&&w<=.9?w/.9:-1,uHue:N?[1,0]:[Math.cos(A),Math.sin(A)]}),t.bindVertexArray(this.quadVao),t.drawArrays(t.TRIANGLES,0,3),t.bindVertexArray(null)}buildWeb(a,t){let e=this.web,r=a.params,s=r[q.fire],n=r[q.scatter],{th:i,phi:h,pitch:c,R:p,C:f,S:D,amp:P,flash:K,morph:W,ring:k,heat:H}=t,w=a.stateAge,_=.07*Math.exp(-w/.55)*Math.sin(w*7.5),d=new Float32Array(e.NN),b=new Float32Array(e.NN),L=new Float32Array(e.NN);for(let u=0;u<e.NN;u++){let l=e.seed[u],m=.72+.1*Math.max(W,k)+.04*Math.sin(12*i+l)+.05*P*Math.sin(66*i+l*2),g=e.pos[u*3]*m+.035*Math.sin(i*2+l)+.02*Math.sin(i*5+l*3)+_*e.jit[u*3],M=e.pos[u*3+1]*m+.035*Math.sin(i*3+l*2)+.02*Math.cos(i*4+l)+_*e.jit[u*3+1],y=e.pos[u*3+2]*m+.035*Math.cos(i*2+l*1.7)+_*e.jit[u*3+2];[g,M,y]=vt(g,M,y,h,W,i),n>.001&&([g,M,y]=xt(g,M,y,h,n*.8));let[U,A,N]=dt(g,M,y,this.yaw,c),S=3.4/(3.4-N);d[u]=f+U*p*S,b[u]=f+A*p*S,L[u]=Math.min(1,Math.max(0,(N+1.2)/2.4))}let B=.35+.65*Math.max(W,k),C=s+.3*P+.8*K,x=new Float32Array(e.NN),v=this.pointData,V=v.length/4,F=0,z=(u,l,m,g)=>{F>=V||u<0||l<0||u>=D||l>=D||(v[F*4]=u,v[F*4+1]=l,v[F*4+2]=m,v[F*4+3]=g,F++)};for(let u=0;u<e.NE;u++){let l=e.edges[u*2],m=e.edges[u*2+1];e.dir[u]&&([l,m]=[m,l]);let g=e.bend[u]*(1+.35*Math.sin(i*3+u))+_*.6*Math.sin(u*1.7),M=(d[l]+d[m])/2-(b[m]-b[l])*g,y=(b[l]+b[m])/2+(d[m]-d[l])*g,U=Math.hypot(d[m]-d[l],b[m]-b[l]),A=Math.max(8,Math.floor(U*2)),N=(L[l]+L[m])/2,S=(.05+.16*N*N)*(B+.4*P+.3*H)*2;for(let E=0;E<A;E++){let R=E/(A-1);z((1-R)**2*d[l]+2*(1-R)*R*M+R*R*d[m],(1-R)**2*b[l]+2*(1-R)*R*y+R*R*b[m],S,0)}let G=rt((C-e.rank[u])*3);if(G>0){let E=(e.off[u]+e.spd[u]*this.pulse)%1,R=Math.pow(Math.sin(Math.PI*E),.6),nt=G*(.6+1.4*N)*.55*(.45+.55*B)*(120/A)*.5;for(let Q=0;Q<A;Q++){let Z=Q/(A-1),T=Math.min(1,Math.max(0,E-Z*(.18+.1*H))),ot=(1-Z)**2*R;z((1-T)**2*d[l]+2*(1-T)*T*M+T*T*d[m],(1-T)**2*b[l]+2*(1-T)*T*y+T*T*b[m],0,ot*nt)}x[m]+=G*Math.exp(-(((1-E)/.12)**2)),x[l]+=G*.5*Math.exp(-((E/.12)**2))}}for(let u=0;u<e.NN;u++)z(d[u],b[u],0,.3*(.6+1.6*L[u]**2)*(1+2.5*Math.min(1.5,x[u]))*B);return F}dispose(){let a=this.gl;for(let t of Object.values(this.targets))a.deleteFramebuffer(t.fb),a.deleteTexture(t.tex);this.targets={}}};window.PatyNeuralOrb={NeuralOrb:j,OrbParams:Y,ORB_PARAMS:X};})();
