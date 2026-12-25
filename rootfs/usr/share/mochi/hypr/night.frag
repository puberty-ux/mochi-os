#version 300 es
// Night Light where the graphics card can't tint a screen by itself (mochi_graphics.py, "matrix"): Hyprland does it
// while it draws. The same colours as hyprsunset at 4500 K. Pictures of the screen stay without it.
precision highp float;
in vec2 v_texcoord;
uniform sampler2D tex;
layout(location = 0) out vec4 fragColor;
void main() {
    vec4 colour = texture(tex, v_texcoord);
    fragColor = vec4(colour.rgb * vec3(1.0, 0.853, 0.735), colour.a);
}
