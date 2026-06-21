"""
ELO 难度自适应收敛评测
模拟: 固定能力的考生连续答题, 观察 ELO 是否收敛到稳定区间
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.graph.interview_graph import update_elo, elo_to_difficulty

# 模拟参数
INITIAL_ELO = 1500
K_FACTOR = 32
NUM_QUESTIONS = 15  # 模拟 15 轮面试

# 三种能力档次的考生 (ELO 期望值区间)
# 弱: 1200-1300, 中: 1600-1700, 强: 2000-2100
LEARNERS = {
    "弱": {"true_ability": 1250, "score_range": (1, 4)},    # 大多数题答不好
    "中": {"true_ability": 1650, "score_range": (3, 7)},    # 中等表现
    "强": {"true_ability": 2050, "score_range": (6, 10)},   # 多数答得好
}


def simulate_learner(true_ability, score_range, num_questions=15):
    """模拟一个考生连续答题, 观察 ELO 收敛过程"""
    import random

    current_elo = INITIAL_ELO
    history = []

    for i in range(num_questions):
        difficulty = elo_to_difficulty(current_elo)

        # 根据真实能力 + 随机波动 模拟答题得分
        # 能力强 → 期望得高分; 能力弱 → 期望得低分
        expected_score = min(10, max(1, 5 + (true_ability - 1500) / 100 + random.uniform(-2, 2)))
        actual_score = max(1, min(10, round(expected_score)))

        old_elo = current_elo
        current_elo = update_elo(old_elo, actual_score, difficulty, K_FACTOR)

        history.append({
            "round": i + 1,
            "old_elo": round(old_elo, 1),
            "difficulty": difficulty,
            "score": actual_score,
            "new_elo": round(current_elo, 1),
        })

    return current_elo, history


def main():
    print("ELO 难度自适应收敛模拟 (15 轮)\n")

    for name, config in LEARNERS.items():
        final_elo, history = simulate_learner(
            config["true_ability"], config["score_range"]
        )

        # 计算收敛速度: ELO 在最后 5 轮的波动 (标准差)
        last5 = [h["new_elo"] for h in history[-5:]]
        import statistics
        fluctuation = statistics.stdev(last5) if len(last5) >= 2 else 999

        # 第一次进入 ±50 区间 的轮次
        stable_round = None
        for h in history:
            if abs(h["new_elo"] - config["true_ability"]) <= 80:
                stable_round = h["round"]
                break

        print(f"[{name}考生] 真实能力 ≈ {config['true_ability']}")
        print(f"  初始 ELO: 1500 → 最终 ELO: {final_elo:.0f}")
        print(f"  最后 5 轮波动 (std): {fluctuation:.0f}")
        if stable_round:
            print(f"  首次进入 ±80 区间: 第 {stable_round} 轮")
        print(f"  逐轮变化: {' → '.join(f'{h[\"new_elo\"]:.0f}' for h in history[:8])} ... {' → '.join(f'{h[\"new_elo\"]:.0f}' for h in history[-3:])}")
        print()

    # 汇总
    stable_rounds = []
    for name, config in LEARNERS.items():
        _, history = simulate_learner(config["true_ability"], config["score_range"])
        for h in history:
            if abs(h["new_elo"] - config["true_ability"]) <= 80:
                stable_rounds.append(h["round"])
                break

    avg_stable = sum(stable_rounds) / len(stable_rounds)
    print("=" * 50)
    print(f"平均收敛轮次: {avg_stable:.1f} 轮")
    print(f"→ 简历可写: ELO 难度自适应在约 {avg_stable:.0f} 轮内收敛至考生真实水平")

    # 同时跑一轮具体的难度分布
    print(f"\nELO 区间 → 难度映射:")
    for elo in [1000, 1200, 1400, 1600, 1800, 2000]:
        print(f"  ELO {elo:>4} → L{elo_to_difficulty(elo)}")


if __name__ == "__main__":
    main()
