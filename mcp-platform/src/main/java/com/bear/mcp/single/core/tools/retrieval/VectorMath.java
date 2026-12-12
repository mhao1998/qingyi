package com.bear.mcp.single.core.tools.retrieval;

/** 向量归一化与余弦相似度，供稠密检索与测试共用。 */
public final class VectorMath {

    private VectorMath() {
    }

    /** L2 归一化；全零向量返回 null，表示该文本没有可用特征。 */
    public static float[] normalize(float[] vector) {
        if (vector == null || vector.length == 0) {
            return null;
        }
        double sum = 0;
        for (float value : vector) {
            sum += (double) value * value;
        }
        if (sum <= 0) {
            return null;
        }
        double norm = Math.sqrt(sum);
        float[] unit = new float[vector.length];
        for (int i = 0; i < vector.length; i++) {
            unit[i] = (float) (vector[i] / norm);
        }
        return unit;
    }

    public static double cosine(float[] left, float[] right) {
        if (left == null || right == null || left.length == 0 || left.length != right.length) {
            return 0;
        }
        double dot = 0;
        double leftNorm = 0;
        double rightNorm = 0;
        for (int i = 0; i < left.length; i++) {
            dot += (double) left[i] * right[i];
            leftNorm += (double) left[i] * left[i];
            rightNorm += (double) right[i] * right[i];
        }
        if (dot == 0 || leftNorm <= 0 || rightNorm <= 0) {
            return 0;
        }
        return dot / (Math.sqrt(leftNorm) * Math.sqrt(rightNorm));
    }
}
