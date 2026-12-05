import { describe, expect, it } from "vitest";
import { buildPrompt, cosineSimilarity, project2D, topK, type Chunk } from "../src/rag";

function chunk(id: string, embedding: number[], text = `text ${id}`): Chunk {
  return { id, source: "cv.md", heading: "Experience", text, embedding, xy: [0, 0] };
}

describe("cosineSimilarity", () => {
  it("is 1 for vectors pointing the same way, whatever their length", () => {
    expect(cosineSimilarity([1, 2, 3], [2, 4, 6])).toBeCloseTo(1);
  });

  it("is 0 for orthogonal vectors and -1 for opposite ones", () => {
    expect(cosineSimilarity([1, 0], [0, 1])).toBeCloseTo(0);
    expect(cosineSimilarity([1, 0], [-1, 0])).toBeCloseTo(-1);
  });

  it("returns 0 instead of NaN for a zero vector", () => {
    expect(cosineSimilarity([0, 0], [1, 1])).toBe(0);
  });

  it("refuses vectors of different sizes (a model mismatch between ingest and query)", () => {
    expect(() => cosineSimilarity([1, 0], [1, 0, 0])).toThrow(/mismatch/);
  });
});

describe("topK", () => {
  const chunks = [chunk("far", [0, 1]), chunk("close", [1, 0.1]), chunk("medium", [1, 1])];

  it("returns the k most similar chunks, best first", () => {
    const hits = topK([1, 0], chunks, 2);
    expect(hits.map((h) => h.chunk.id)).toEqual(["close", "medium"]);
    expect(hits[0].score).toBeGreaterThan(hits[1].score);
  });

  it("returns every chunk when k is larger than the index", () => {
    expect(topK([1, 0], chunks, 10)).toHaveLength(3);
  });
});

describe("project2D", () => {
  it("centres the vector on the mean and projects it on both axes", () => {
    const projection = { mean: [1, 1, 1], components: [[1, 0, 0], [0, 1, 0]] };
    expect(project2D([3, 0, 5], projection)).toEqual([2, -1]);
  });
});

describe("buildPrompt", () => {
  const hits = [
    { chunk: chunk("a", [1], "Built a SvelteKit dashboard"), score: 0.9 },
    { chunk: chunk("b", [1], "Speaks Catalan and Spanish"), score: 0.7 },
  ];

  it("numbers the passages in ranking order so the answer can cite them", () => {
    const { user } = buildPrompt("What has Alex built?", hits, "Alex");
    expect(user).toContain("[1] (cv.md › Experience)\nBuilt a SvelteKit dashboard");
    expect(user).toContain("[2] (cv.md › Experience)\nSpeaks Catalan and Spanish");
    expect(user.endsWith("Question: What has Alex built?")).toBe(true);
  });

  it("tells the model to stay grounded and admit when it does not know", () => {
    const { system } = buildPrompt("q", hits, "Alex");
    expect(system).toMatch(/ONLY/);
    expect(system).toMatch(/don't have that information about Alex/);
    expect(system).toMatch(/Catalan, Spanish or English/);
    expect(system).toMatch(/do not cite anything/);
  });
});
