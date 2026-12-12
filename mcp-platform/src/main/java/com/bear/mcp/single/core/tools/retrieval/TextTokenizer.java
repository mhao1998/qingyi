package com.bear.mcp.single.core.tools.retrieval;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 中英混合分词：英文按词切分，中文按二元组切分。
 *
 * <p>BM25、词频余弦与 hashing 向量共用同一套切分，避免不同检索信号对同一句话
 * 给出不一致的词表。</p>
 */
public final class TextTokenizer {

    private static final Pattern LATIN = Pattern.compile("[a-z0-9_]+");
    private static final Pattern CJK = Pattern.compile("[\\u4e00-\\u9fff]+");

    private TextTokenizer() {
    }

    public static List<String> tokenize(String text) {
        if (text == null || text.isBlank()) {
            return List.of();
        }
        String lower = text.toLowerCase(Locale.ROOT);
        LinkedHashSet<String> tokens = new LinkedHashSet<>();
        Matcher latin = LATIN.matcher(lower);
        while (latin.find()) {
            if (latin.group().length() >= 2) {
                tokens.add(latin.group());
            }
        }
        Matcher cjk = CJK.matcher(lower);
        while (cjk.find()) {
            String run = cjk.group();
            if (run.length() == 1) {
                tokens.add(run);
                continue;
            }
            for (int i = 0; i + 1 < run.length(); i++) {
                tokens.add(run.substring(i, i + 2));
            }
        }
        return new ArrayList<>(tokens);
    }
}
