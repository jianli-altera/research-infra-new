// Single shared interface for test data
export interface TestCaseData {
  taskId: string;
  userQuery: string;
  initialFile: File | null;
  supplementaryFiles: File[];
  goldenFile: File | null;
  goldenQuery: string;
  tags: string[];
}

// Process files from a folder and extract test case data
export async function processTestFiles(
  files: File[],
  folderName?: string,
): Promise<TestCaseData | null> {
  // Categorize files inline - no need for separate interface
  let promptFile: File | null = null;
  let initFile: File | null = null;
  let goldenFile: File | null = null;
  let goldenQueryFile: File | null = null;
  let tagsFile: File | null = null;
  const supplementaryFiles: File[] = [];

  for (const file of files) {
    const fileName = file.name.toLowerCase();

    if (
      fileName.endsWith(".txt") &&
      fileName.includes("prompt") &&
      fileName !== "tags.txt"
    ) {
      console.log("| Found prompt file", file.name);
      promptFile = file;
    } else if (
      fileName === "golden_query.txt" ||
      (fileName.endsWith(".txt") && fileName.includes("golden"))
    ) {
      console.log("| Found golden query file", file.name);
      goldenQueryFile = file;
    } else if (fileName.endsWith(".txt") && fileName.includes("tags")) {
      tagsFile = file;
    } else if (
      (fileName.endsWith(".xlsx") || fileName.endsWith(".xls")) &&
      (fileName.includes("init") ||
        fileName.includes("blank") ||
        fileName.includes("empty"))
    ) {
      initFile = file;
    } else if (
      fileName.endsWith(".json") &&
      (fileName.includes("recovery") || fileName.includes("save"))
    ) {
      initFile = file;
    } else if (
      (fileName.endsWith(".xlsx") || fileName.endsWith(".xls")) &&
      (fileName.includes("golden") || fileName.includes("complete"))
    ) {
      goldenFile = file;
    } else if (fileName[0] !== ".") {
      // ignore hidden files
      supplementaryFiles.push(file);
    }
  }

  const text = await promptFile?.text();
  const query = text?.trim();
  // Must have at least a prompt file
  if (!text) {
    console.log(
      "| missing prompt; returning null with",
      promptFile,
      "and",
      query,
    );
    return null;
  }

  // Must also have a golden file
  if (!goldenFile) {
    console.log("| missing golden file; returning null with", goldenFile);
    return null;
  }

  // Must also have a tags file (required in Python)
  if (!tagsFile) {
    console.log("| missing tags file; returning null");
    return null;
  }

  const testCase: TestCaseData = {
    taskId: folderName ? folderName.replace(/\s+/g, "_") : "",
    userQuery: query || "",
    initialFile: initFile,
    supplementaryFiles,
    goldenFile,
    goldenQuery: "",
    tags: [],
  };

  if (goldenQueryFile) {
    const text = await goldenQueryFile.text();
    testCase.goldenQuery = text.trim();
    if (testCase.goldenQuery.length === 0) {
      console.log("| empty golden query", goldenQueryFile.name);
    }
  }

  if (tagsFile) {
    const text = await tagsFile.text();
    const tags = text
      .split(",")
      .map((tag) => tag.trim().toLowerCase().replace(/\s+/g, "_"))
      .filter((tag) => tag.length > 0);
    testCase.tags = tags;
  }

  return testCase;
}
