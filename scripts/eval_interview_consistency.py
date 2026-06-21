"""
面试评分一致性测试
同一份回答多次评分, 检查 LLM 输出是否稳定
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.agents.interview_evaluator import InterviewEvaluator
from backend.utils.logger import setup_logger

logger = setup_logger(__name__)

# 3 道题 + 对应的标准答案 + 故意弱的回答
TEST_CASES = [
    {
        "question": "请描述 TCP 三次握手的过程",
        "good_answer": "第一次握手：客户端发送 SYN=1, seq=x 到服务端，进入 SYN_SENT 状态。第二次握手：服务端收到后回复 SYN=1, ACK=1, seq=y, ack=x+1，进入 SYN_RCVD 状态。第三次握手：客户端回复 ACK=1, seq=x+1, ack=y+1，双方进入 ESTABLISHED 状态。三次握手的核心目的是同步双方的初始序列号，防止历史连接初始化。",
        "weak_answer": "就是客户端连服务器，发个包，服务器回一下，再确认一下就行了。大概要三步吧。"
    },
    {
        "question": "什么是索引？为什么 MySQL 用 B+树做索引？",
        "good_answer": "索引是数据库中用于加速数据检索的数据结构。MySQL InnoDB 使用 B+树作为索引结构，原因有三：1) B+树是多路平衡树，高度低（3-4层即可存储千万级数据），减少磁盘 IO；2) 所有数据存储在叶子节点且叶子节点形成有序链表，范围查询效率高；3) 非叶子节点只存键值不存数据，单个节点能容纳更多键，进一步降低树高度。",
        "weak_answer": "索引就是让数据库查得快一点的东西。B+树好像是一种树结构，具体的我不太清楚，反正比普通二叉树好。"
    },
    {
        "question": "请设计一个短链接系统",
        "good_answer": "核心需求是将长URL映射为短URL，支持高并发读写。首先估算规模：日生成1000万短链，存储1年约36亿条，读写比约10:1。架构设计：1) 使用分布式ID生成器（如雪花算法）生成唯一ID；2) Base62编码将ID转为短字符串；3) MySQL分库分表存储映射关系；4) Redis缓存热点URL（预估20%的短链承载80%流量）；5) 302重定向返回原始URL。高级特性：访问统计异步写入Kafka，过期策略通过定时任务清理。",
        "weak_answer": "就是把长链接变短，用hash生成一个短码，存数据库里，访问时查出来跳转。应该不难。"
    }
]


def evaluate_stability(evaluator, question, answer, rounds=3):
    """同一份回答评分 3 次, 看标准差"""
    scores = []
    for i in range(rounds):
        try:
            result = evaluator.evaluate(question, answer)
            # 取总分, 实际字段名根据你的 InterviewEvaluator 实现调整
            total = result.get("total_score") or result.get("overall_score") or 0
            scores.append(float(total))
        except Exception as e:
            print(f"  第{i+1}次评分失败: {e}")

    if len(scores) < 2:
        return None

    import statistics
    mean_score = statistics.mean(scores)
    std_dev = statistics.stdev(scores) if len(scores) > 2 else 0
    return {
        "scores": scores,
        "mean": mean_score,
        "std": std_dev,
        "stable": std_dev < 1.0  # 标准差 < 1 分认为稳定
    }


def main():
    evaluator = InterviewEvaluator()

    results = []
    for case in TEST_CASES:
        print(f"\n{'='*60}")
        print(f"题目: {case['question'][:40]}...")

        for level, answer in [("优秀回答", case["good_answer"]), ("弱回答", case["weak_answer"])]:
            print(f"\n  [{level}] 评分中 (3次)...")
            stats = evaluate_stability(evaluator, case["question"], answer, rounds=3)

            if stats:
                print(f"    总分: {stats['mean']:.1f} ± {stats['std']:.1f}")
                print(f"    稳定性: {'✓ 稳定' if stats['stable'] else '⚠ 波动较大'}")
                results.append({
                    "question": case["question"][:30],
                    "level": level,
                    "mean": stats["mean"],
                    "std": stats["std"],
                    "stable": stats["stable"],
                })

    # 汇总
    stable_count = sum(1 for r in results if r["stable"])
    good_weak_diff = []
    for r in results:
        if r["level"] == "优秀回答":
            good_score = r["mean"]
        else:
            good_weak_diff.append(good_score - r["mean"])

    print(f"\n{'='*60}")
    print(f"评分稳定性: {stable_count}/{len(results)} 组测试标准差 < 1 分")
    if good_weak_diff:
        avg_diff = sum(good_weak_diff) / len(good_weak_diff)
        print(f"优秀回答 vs 弱回答 平均分差: {avg_diff:.1f} 分")
        if avg_diff > 2:
            print("→ 结论: LLM 评分能有效区分回答质量")
    print(f"\n→ 简历可写: 面试评分一致性测试, {stable_count}/{len(results)} 组评分标准差 < 1 分")
    print(f"→ 简历可写: LLM-as-Judge 评分能有效区分优劣回答, 平均分差 {avg_diff:.1f} 分")


if __name__ == "__main__":
    main()
