// Body-part keys of CONTRACT.md mapped to the mannequins (fitted to the Rodin 2.5 figures and busts, 17.12.2026) (model space: metres, y up, feet at 0, +z front).
// caps: [ax, ay, az, bx, by, bz, radius, side]  side: 0 any, 1 front only, -1 back only
// m: mirrored over x.  a: hotspot anchor.  v: camera view { t: target, th: azimuth (0 front, PI back), span: metres framed }
// mask: the whole face, drawn by its own outline (FACE_LINE) and not by caps; the value is the z of the head's axis.
// g: 'face' parts live on the bust (face view), 'body' parts on the full figure.
// 23.12.2026: `brows` is the glabella (one area between the eyebrows, not the eyebrows); new parts `neck_back`, `thighs_back`
// (back side only, the camera goes behind the figure) and `sideburns` (the strip in front of the ear).
const PI = Math.PI;
// the outline of the whole face, one half, top to bottom: [degrees around the head's axis (0 = the nose), y].
// It runs just inside the hairline (hair.bin), down in front of the ear and along the edge of the jaw; the other half is mirrored.
const FACE_LINE = [[0, 1.705], [24, 1.707], [42, 1.698], [54, 1.681], [63, 1.662], [69, 1.641], [70, 1.62], [67, 1.6], [59, 1.582], [45, 1.566], [29, 1.554], [14, 1.547], [0, 1.545]];
const FACE_R = 0.074; // the head's radius: turns degrees into metres along the skin
// the woman's figure (body.bin, bust.bin)
const F = {
  // ----- face (bust) -----
  forehead:   { g: 'face', caps: [[-0.03, 1.699, 0.062, 0.03, 1.699, 0.062, 0.035, 1]], a: [0, 1.703, 0.085], v: { t: [0, 1.675, 0.03], th: 0, span: 0.3 } },
  brows:      { g: 'face', caps: [[-0.003, 1.664, 0.086, 0.003, 1.664, 0.086, 0.019, 1], [0, 1.66, 0.085, 0, 1.65, 0.084, 0.016, 1]], a: [0, 1.659, 0.09], v: { t: [0, 1.65, 0.04], th: 0.1, span: 0.2 } },
  eyes:       { g: 'face', m: 1, caps: [[0.032, 1.637, 0.067, 0.032, 1.637, 0.067, 0.018, 1]], a: [-0.032, 1.637, 0.08], v: { t: [0, 1.635, 0.04], th: -0.12, span: 0.26 } },
  nose:       { g: 'face', caps: [[0, 1.646, 0.08, 0, 1.604, 0.1, 0.0155, 1]], a: [0, 1.612, 0.115], v: { t: [0, 1.62, 0.05], th: 0.35, span: 0.26 } },
  cheeks:     { g: 'face', m: 1, caps: [[0.047, 1.606, 0.045, 0.047, 1.606, 0.045, 0.027, 1]], a: [0.05, 1.606, 0.075], v: { t: [0, 1.61, 0.03], th: 0.4, span: 0.28 } },
  upper_lip:  { g: 'face', m: 1, caps: [[0, 1.593, 0.088, 0.019, 1.592, 0.08, 0.0105, 1]], a: [0, 1.592, 0.087], v: { t: [0, 1.578, 0.05], th: 0, span: 0.22 } },
  lips:       { g: 'face', m: 1, caps: [[0, 1.577, 0.086, 0.011, 1.577, 0.083, 0.0145, 1], [0.011, 1.577, 0.083, 0.02, 1.577, 0.077, 0.0115, 1]], a: [0, 1.577, 0.095], v: { t: [0, 1.575, 0.05], th: 0, span: 0.22 } },
  chin:       { g: 'face', caps: [[0, 1.551, 0.069, 0, 1.551, 0.069, 0.02, 1]], a: [0, 1.551, 0.09], v: { t: [0, 1.562, 0.04], th: 0, span: 0.24 } },
  jaw:        { g: 'face', m: 1, caps: [[0.056, 1.577, -0.003, 0.022, 1.543, 0.056, 0.014, 0]], a: [-0.046, 1.562, 0.03], v: { t: [0, 1.568, 0.02], th: -0.75, span: 0.28 } },
  neck:       { g: 'face', caps: [[0, 1.465, -0.034, 0, 1.52, -0.026, 0.064, 0]], a: [0, 1.49, 0.03], v: { t: [0, 1.495, 0], th: 0, span: 0.36 } },
  neck_back:  { g: 'face', caps: [[0, 1.505, -0.079, 0, 1.558, -0.066, 0.05, -1], [-0.02, 1.497, -0.081, 0.02, 1.497, -0.081, 0.042, -1]], a: [0, 1.53, -0.075], v: { t: [0, 1.54, -0.01], th: PI, span: 0.38 } },
  sideburns:  { g: 'face', m: 1, caps: [[0.069, 1.657, 0.01, 0.064, 1.614, 0.013, 0.015, 0]], a: [0.068, 1.638, 0.012], v: { t: [0, 1.625, 0.01], th: 0.95, span: 0.28 } },
  face_full:  { g: 'face', mask: 0, caps: [], a: [-0.044, 1.593, 0.066], v: { t: [0, 1.625, 0.02], th: 0, span: 0.34 } },
  scalp:      { g: 'face', caps: [[0, 1.688, -0.012, 0, 1.65, -0.045, 0.086, 0]], a: [0, 1.746, 0], v: { t: [0, 1.675, 0], th: 0.5, ph: 1.12, span: 0.36 } },
  // ----- body -----
  underarms:  { g: 'body', m: 1, caps: [[0.128, 1.318, -0.02, 0.142, 1.275, -0.022, 0.04, 0]], a: [0.14, 1.295, 0.02], v: { t: [0, 1.3, 0], th: 0, span: 0.6 } },
  shoulders:  { g: 'body', m: 1, caps: [[0.125, 1.402, -0.012, 0.172, 1.378, -0.008, 0.056, 0]], a: [-0.158, 1.41, 0.02], v: { t: [0, 1.38, 0], th: 0, span: 0.6 } },
  arms_full:  { g: 'body', m: 1, caps: [[0.165, 1.31, -0.03, 0.205, 1.1, -0.026, 0.045, 0], [0.205, 1.1, -0.026, 0.25, 0.905, 0.028, 0.04, 0], [0.252, 0.89, 0.03, 0.26, 0.77, 0.04, 0.04, 0]], a: [-0.2, 1.17, 0.005], v: { t: [0, 1.06, 0], th: 0, span: 0.95 } },
  upper_arms: { g: 'body', m: 1, caps: [[0.165, 1.31, -0.03, 0.2, 1.125, -0.03, 0.045, 0]], a: [0.19, 1.2, 0.0], v: { t: [0, 1.22, 0], th: 0, span: 0.62 } },
  forearms:   { g: 'body', m: 1, caps: [[0.21, 1.075, -0.018, 0.25, 0.905, 0.028, 0.04, 0]], a: [0.233, 0.99, 0.03], v: { t: [0, 0.99, 0], th: 0, span: 0.62 } },
  hands:      { g: 'body', m: 1, caps: [[0.252, 0.885, 0.03, 0.26, 0.77, 0.04, 0.04, 0]], a: [-0.26, 0.81, 0.065], v: { t: [0, 0.82, 0], th: 0, span: 0.6 } },
  chest:      { g: 'body', caps: [[-0.055, 1.29, 0.02, 0.055, 1.29, 0.02, 0.1, 1]], a: [0, 1.34, 0.09], v: { t: [0, 1.28, 0], th: 0, span: 0.52 } },
  areola:     { g: 'body', m: 1, caps: [[0.068, 1.287, 0.106, 0.068, 1.287, 0.106, 0.022, 1]], a: [-0.068, 1.289, 0.125], v: { t: [0, 1.28, 0.03], th: -0.3, span: 0.44 } },
  abdomen:    { g: 'body', caps: [[0, 0.995, 0.01, 0, 1.115, 0.01, 0.105, 1]], a: [0.05, 1.1, 0.08], v: { t: [0, 1.05, 0], th: 0, span: 0.52 } },
  abdomen_line: { g: 'body', caps: [[0, 0.915, 0.072, 0, 1.04, 0.09, 0.02, 1]], a: [0, 0.98, 0.1], v: { t: [0, 0.98, 0.03], th: 0, span: 0.44 } },
  back:       { g: 'body', caps: [[0, 1.13, -0.02, 0, 1.33, -0.02, 0.14, -1]], a: [0, 1.26, -0.1], v: { t: [0, 1.22, 0], th: PI, span: 0.62 } },
  lower_back: { g: 'body', caps: [[-0.05, 1.005, -0.03, 0.05, 1.005, -0.03, 0.082, -1]], a: [0, 1.02, -0.08], v: { t: [0, 1.02, 0], th: PI, span: 0.5 } },
  buttocks:   { g: 'body', m: 1, caps: [[0.066, 0.872, -0.05, 0.066, 0.872, -0.05, 0.098, -1]], a: [0.07, 0.875, -0.12], v: { t: [0, 0.88, 0], th: PI, span: 0.52 } },
  bikini_line:    { g: 'body', m: 1, caps: [[0.04, 0.866, 0.071, 0.114, 0.945, 0.07, 0.017, 1]], a: [-0.085, 0.89, 0.09], v: { t: [0, 0.88, 0.02], th: 0, span: 0.46 } },
  bikini_classic: { g: 'body', m: 1, caps: [[0.04, 0.866, 0.071, 0.114, 0.945, 0.07, 0.02, 1], [0, 0.875, 0.065, 0.03, 0.87, 0.068, 0.036, 1]], a: [0.085, 0.89, 0.09], v: { t: [0, 0.88, 0.02], th: 0, span: 0.46 } },
  bikini_deep:    { g: 'body', caps: [[0, 0.808, 0.02, 0, 0.868, 0.066, 0.062, 1], [0, 0.8, -0.02, 0, 0.81, 0.03, 0.04, 0]], a: [0, 0.836, 0.09], v: { t: [0, 0.86, 0.02], th: 0, span: 0.46 } },
  legs_full:  { g: 'body', m: 1, caps: [[0.085, 0.79, 0, 0.07, 0.495, 0.004, 0.092, 0], [0.07, 0.47, 0.004, 0.064, 0.085, -0.012, 0.066, 0], [0.052, 0.06, -0.03, 0.06, 0.03, 0.1, 0.048, 0]], a: [-0.086, 0.62, 0.08], v: { t: [0, 0.45, 0], th: 0, span: 1.05 } },
  thighs:     { g: 'body', m: 1, caps: [[0.085, 0.785, 0, 0.072, 0.545, 0.004, 0.09, 0]], a: [0.084, 0.68, 0.08], v: { t: [0, 0.66, 0], th: 0, span: 0.62 } },
  thighs_back: { g: 'body', m: 1, caps: [[0.085, 0.77, 0, 0.072, 0.545, 0.004, 0.09, -1]], a: [-0.084, 0.68, -0.08], v: { t: [0, 0.66, 0], th: PI, span: 0.62 } },
  knees:      { g: 'body', m: 1, caps: [[0.07, 0.478, 0.008, 0.07, 0.478, 0.008, 0.06, 0]], a: [0.07, 0.478, 0.06], v: { t: [0, 0.48, 0], th: 0, span: 0.46 } },
  shins:      { g: 'body', m: 1, caps: [[0.07, 0.415, 0, 0.064, 0.105, -0.012, 0.064, 0]], a: [0.068, 0.27, 0.04], v: { t: [0, 0.27, 0], th: 0, span: 0.62 } },
  feet:       { g: 'body', m: 1, caps: [[0.052, 0.06, -0.03, 0.06, 0.03, 0.1, 0.048, 0]], a: [-0.058, 0.05, 0.1], v: { t: [0, 0.1, 0.03], th: 0.3, ph: 1.2, span: 0.46 } },
  body_full:  { g: 'body', all: 1.475, caps: [], a: [-0.118, 1.12, 0.06], v: { t: [0, 0.86, 0], th: 0, span: 1.95 } },
};

// the man's figure (body-m.bin, bust-m.bin, 17.12.2026): the same keys; his face sits about 4 cm further forward,
// his feet and legs 2-3 cm further apart, shoulders wider, the armpit lower, the arms hang straighter
const fv = (k, dz = 0) => ({ ...F[k].v, t: [F[k].v.t[0], F[k].v.t[1], F[k].v.t[2] + dz] });
const M = {
  ...F,
  // ----- face (bust) -----
  forehead:   { g: 'face', caps: [[-0.03, 1.7, 0.101, 0.03, 1.7, 0.101, 0.036, 1]], a: [0, 1.705, 0.125], v: fv('forehead', 0.038) },
  brows:      { g: 'face', caps: [[-0.004, 1.665, 0.127, 0.004, 1.665, 0.127, 0.0195, 1], [0, 1.66, 0.126, 0, 1.65, 0.125, 0.017, 1]], a: [0, 1.659, 0.13], v: fv('brows', 0.038) },
  eyes:       { g: 'face', m: 1, caps: [[0.033, 1.636, 0.103, 0.033, 1.636, 0.103, 0.018, 1]], a: [-0.033, 1.636, 0.115], v: fv('eyes', 0.038) },
  nose:       { g: 'face', caps: [[0, 1.648, 0.118, 0, 1.606, 0.146, 0.016, 1]], a: [0, 1.612, 0.165], v: fv('nose', 0.04) },
  cheeks:     { g: 'face', m: 1, caps: [[0.05, 1.603, 0.085, 0.05, 1.603, 0.085, 0.028, 1]], a: [0.053, 1.603, 0.115], v: fv('cheeks', 0.038) },
  upper_lip:  { g: 'face', m: 1, caps: [[0, 1.592, 0.131, 0.02, 1.592, 0.12, 0.0105, 1]], a: [0, 1.593, 0.135], v: fv('upper_lip', 0.038) },
  lips:       { g: 'face', m: 1, caps: [[0, 1.578, 0.126, 0.011, 1.578, 0.122, 0.015, 1], [0.011, 1.578, 0.122, 0.021, 1.578, 0.115, 0.012, 1]], a: [0, 1.58, 0.13], v: fv('lips', 0.038) },
  chin:       { g: 'face', caps: [[0, 1.551, 0.104, 0, 1.551, 0.104, 0.022, 1]], a: [0, 1.551, 0.125], v: fv('chin', 0.038) },
  jaw:        { g: 'face', m: 1, caps: [[0.064, 1.578, 0.03, 0.028, 1.54, 0.095, 0.015, 0]], a: [-0.052, 1.562, 0.07], v: fv('jaw', 0.038) },
  neck:       { g: 'face', caps: [[0, 1.465, -0.032, 0, 1.52, -0.022, 0.072, 0]], a: [0, 1.49, 0.035], v: fv('neck') },
  neck_back:  { g: 'face', caps: [[0, 1.512, -0.083, 0, 1.563, -0.051, 0.052, -1], [-0.025, 1.502, -0.09, 0.025, 1.502, -0.09, 0.045, -1]], a: [0, 1.535, -0.066], v: { t: [0, 1.545, 0], th: PI, span: 0.38 } },
  sideburns:  { g: 'face', m: 1, caps: [[0.07, 1.66, 0.045, 0.065, 1.615, 0.049, 0.0155, 0]], a: [0.068, 1.64, 0.047], v: fv('sideburns', 0.038) },
  face_full:  { g: 'face', mask: 0.035, caps: [], a: [-0.045, 1.601, 0.104], v: fv('face_full', 0.038) },
  scalp:      { g: 'face', caps: [[0, 1.688, 0.026, 0, 1.65, -0.007, 0.088, 0]], a: [0, 1.743, 0.03], v: fv('scalp', 0.03) },
  // ----- body -----
  underarms:  { g: 'body', m: 1, caps: [[0.15, 1.283, -0.02, 0.164, 1.24, -0.022, 0.042, 0]], a: [0.162, 1.262, 0.025], v: { t: [0, 1.27, 0], th: 0, span: 0.6 } },
  shoulders:  { g: 'body', m: 1, caps: [[0.135, 1.415, -0.012, 0.195, 1.39, -0.01, 0.06, 0]], a: [-0.18, 1.425, 0.02], v: F.shoulders.v },
  arms_full:  { g: 'body', m: 1, caps: [[0.19, 1.3, -0.028, 0.211, 1.115, -0.028, 0.048, 0], [0.211, 1.115, -0.028, 0.222, 0.905, 0.036, 0.042, 0], [0.222, 0.89, 0.04, 0.222, 0.77, 0.045, 0.042, 0]], a: [-0.212, 1.17, 0], v: F.arms_full.v },
  upper_arms: { g: 'body', m: 1, caps: [[0.19, 1.3, -0.028, 0.211, 1.115, -0.028, 0.048, 0]], a: [0.212, 1.2, 0.01], v: F.upper_arms.v },
  forearms:   { g: 'body', m: 1, caps: [[0.213, 1.075, -0.014, 0.222, 0.905, 0.036, 0.042, 0]], a: [0.222, 0.99, 0.035], v: F.forearms.v },
  hands:      { g: 'body', m: 1, caps: [[0.222, 0.885, 0.04, 0.222, 0.77, 0.045, 0.042, 0]], a: [-0.225, 0.81, 0.075], v: F.hands.v },
  chest:      { g: 'body', caps: [[-0.065, 1.3, 0.02, 0.065, 1.3, 0.02, 0.105, 1]], a: [0, 1.35, 0.11], v: F.chest.v },
  areola:     { g: 'body', m: 1, caps: [[0.085, 1.295, 0.1, 0.085, 1.295, 0.1, 0.018, 1]], a: [-0.085, 1.297, 0.12], v: { t: [0, 1.29, 0.03], th: -0.3, span: 0.44 } },
  abdomen:    { g: 'body', caps: [[0, 0.995, 0.03, 0, 1.115, 0.03, 0.105, 1]], a: [0.05, 1.1, 0.1], v: F.abdomen.v },
  abdomen_line: { g: 'body', caps: [[0, 0.915, 0.096, 0, 1.04, 0.111, 0.02, 1]], a: [0, 0.98, 0.125], v: F.abdomen_line.v },
  back:       { g: 'body', caps: [[0, 1.13, -0.025, 0, 1.33, -0.025, 0.15, -1]], a: [0, 1.26, -0.11], v: F.back.v },
  lower_back: { g: 'body', caps: [[-0.05, 1.005, -0.022, 0.05, 1.005, -0.022, 0.082, -1]], a: [0, 1.02, -0.08], v: F.lower_back.v },
  buttocks:   { g: 'body', m: 1, caps: [[0.07, 0.885, -0.035, 0.07, 0.885, -0.035, 0.095, -1]], a: [0.075, 0.89, -0.11], v: { t: [0, 0.89, 0], th: PI, span: 0.52 } },
  bikini_line:    { g: 'body', m: 1, caps: [[0.05, 0.88, 0.088, 0.122, 0.962, 0.085, 0.017, 1]], a: [-0.09, 0.92, 0.1], v: { t: [0, 0.9, 0.02], th: 0, span: 0.46 } },
  bikini_classic: { g: 'body', m: 1, caps: [[0.05, 0.88, 0.088, 0.122, 0.962, 0.085, 0.02, 1], [0, 0.95, 0.085, 0.03, 0.945, 0.088, 0.035, 1]], a: [0.09, 0.92, 0.1], v: { t: [0, 0.9, 0.02], th: 0, span: 0.46 } },
  bikini_deep:    { g: 'body', caps: [[0, 0.84, 0.035, 0, 0.93, 0.08, 0.065, 1], [0, 0.82, -0.02, 0, 0.83, 0.03, 0.04, 0]], a: [0, 0.88, 0.12], v: { t: [0, 0.89, 0.02], th: 0, span: 0.46 } },
  legs_full:  { g: 'body', m: 1, caps: [[0.095, 0.8, 0.012, 0.085, 0.495, 0.006, 0.092, 0], [0.085, 0.47, 0.004, 0.08, 0.085, -0.01, 0.066, 0], [0.085, 0.06, -0.025, 0.092, 0.03, 0.12, 0.05, 0]], a: [-0.1, 0.62, 0.09], v: F.legs_full.v },
  thighs:     { g: 'body', m: 1, caps: [[0.095, 0.79, 0.012, 0.085, 0.545, 0.01, 0.09, 0]], a: [0.1, 0.68, 0.09], v: F.thighs.v },
  thighs_back: { g: 'body', m: 1, caps: [[0.095, 0.775, 0.012, 0.085, 0.545, 0.01, 0.09, -1]], a: [-0.1, 0.68, -0.06], v: F.thighs_back.v },
  knees:      { g: 'body', m: 1, caps: [[0.086, 0.482, 0.008, 0.086, 0.482, 0.008, 0.06, 0]], a: [0.086, 0.482, 0.065], v: F.knees.v },
  shins:      { g: 'body', m: 1, caps: [[0.088, 0.415, -0.004, 0.08, 0.105, -0.01, 0.064, 0]], a: [0.088, 0.27, 0.04], v: F.shins.v },
  feet:       { g: 'body', m: 1, caps: [[0.085, 0.06, -0.025, 0.092, 0.03, 0.125, 0.05, 0]], a: [-0.09, 0.05, 0.13], v: { t: [0, 0.1, 0.04], th: 0.3, ph: 1.2, span: 0.48 } },
};

// the figure in use: index.js, stage.js and flat.js read PARTS through this live binding
export let PARTS = F;
export function useFigure(g) { PARTS = g === 'm' ? M : F; }
export const FACE_PARTS = Object.keys(F).filter(k => F[k].g === 'face');

// one half of the face's outline as a smooth curve through FACE_LINE, top to bottom: [radians around the axis, y]
const FACE_HALF = (() => {
  const line = FACE_LINE.map(([d, y]) => [d * PI / 180, y]), n = line.length, out = [];
  const at = i => (i < 0 ? [-line[-i][0], line[-i][1]] : i >= n ? [-line[2 * n - 2 - i][0], line[2 * n - 2 - i][1]] : line[i]); // past the ends: the mirrored half
  for (let i = 0; i < n - 1; i++) {
    const [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
    for (let k = 0; k < 3; k++) {
      const u = k / 3, f = j => 0.5 * (2 * b[j] + (c[j] - a[j]) * u + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * u * u + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * u * u * u);
      out.push([f(0), f(1)]);
    }
  }
  return [...out, line[n - 1]];
})();
const FACE_SKIN = FACE_HALF.map(([t, y]) => [t * FACE_R, y]); // unrolled: metres along the skin
export const FACE_FRONT = FACE_HALF.map(([t, y]) => [Math.sin(t) * FACE_R, y]); // seen from the front (flat.js)
// distance from a point to the outline given by its half, metres: plus inside, minus outside
export function insideBy(half, x, y) {
  x = Math.abs(x);
  let best = 1e9, odd = false;
  for (let i = 1; i < half.length; i++) {
    const ax = half[i - 1][0], ay = half[i - 1][1], by = half[i][1], bx = half[i][0] - ax, dy = by - ay, px = x - ax, py = y - ay;
    const h = Math.min(1, Math.max(0, (px * bx + py * dy) / (bx * bx + dy * dy))), qx = px - bx * h, qy = py - dy * h, d = qx * qx + qy * qy;
    if (d < best) best = d;
    if ((ay > y) !== (by > y) && px < py / dy * bx) odd = !odd;
  }
  return odd ? Math.sqrt(best) : -Math.sqrt(best);
}

// rough size of a part: smaller parts win when a tap lands on several
export function partSize(key) {
  const p = PARTS[key];
  if (!p) return 9;
  if (p.all) return 9;
  if (p.mask != null) return 0.00096;
  let s = 0;
  for (const c of p.caps) s += (Math.hypot(c[3] - c[0], c[4] - c[1], c[5] - c[2]) + c[6]) * c[6] * c[6];
  return s * (p.m ? 2 : 1);
}

// weight 0..1 of a point (with its normal) inside a part
export function partWeight(key, x, y, z, nz) {
  const p = PARTS[key];
  if (!p) return 0;
  if (p.all) return y < p.all ? Math.min(1, (p.all - y) / 0.02) : 0;
  if (p.mask != null) {
    const dz = z - p.mask, r = Math.hypot(x, dz);
    if (dz < 0 || y < 1.53 || y > 1.72 || r < 0.046) return 0; // behind the ears, the crown, under the jaw
    return Math.min(1, Math.max(0, insideBy(FACE_SKIN, Math.atan2(x, dz) * FACE_R, y) / 0.014 + 0.5));
  }
  const ax = p.m ? Math.abs(x) : x;
  let w = 0;
  for (const c of p.caps) {
    const bax = c[3] - c[0], bay = c[4] - c[1], baz = c[5] - c[2];
    const pax = ax - c[0], pay = y - c[1], paz = z - c[2];
    const l2 = bax * bax + bay * bay + baz * baz;
    const h = l2 > 0 ? Math.min(1, Math.max(0, (pax * bax + pay * bay + paz * baz) / l2)) : 0;
    const d = Math.hypot(pax - bax * h, pay - bay * h, paz - baz * h);
    // face zones are small: they fade over half the radius, body zones keep a 2 cm contour
    const soft = p.g === 'face' ? c[6] * 0.5 : Math.min(c[6] * 0.42, 0.02);
    let v = Math.min(1, Math.max(0, (c[6] - d) / soft));
    if (v > 0 && c[7]) { const s = Math.min(1, Math.max(0, (nz * c[7] + 0.12) / 0.3)); v *= s * s * (3 - 2 * s); }
    if (v > w) w = v;
  }
  return w;
}
