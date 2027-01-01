package io.github.ripspeedoflife.chaortic;

/** O que o aparelho tem, e o que isso permite. Sem Android aqui para poder testar no PC. */
record Device(boolean bits64, int vkMajor, int vkMinor, long ramMb) {
    static final int VULKAN = 0, MODERN = 1, OLD = 2;

    /** Nome do texto com a resposta para cada época do jogo. */
    int verdict(int era) {
        if (era == OLD) return ramMb < 1500 ? R.string.r_ram : ramMb < 3500 ? R.string.r_try : R.string.r_ok;
        if (ramMb < 1700) return R.string.r_ram;
        if (ramMb < 2500) return R.string.r_try;
        if (!bits64) return R.string.r_32;
        if (era == VULKAN && (vkMajor < 1 || vkMajor == 1 && vkMinor < 2)) return R.string.r_gl;
        return ramMb < 5500 ? R.string.r_heavy : R.string.r_ok;
    }
}
