import { env } from "@/lib/env";
import { NextRequest, NextResponse } from "next/server";

// Helper function to create database client
async function getDbClient() {
  const { Client } = await import("pg");
  const client = new Client({
    host: env.GCP_DB_HOST,
    port: 5432,
    database: "postgres",
    user: "postgres",
    password: env.GCP_DB_PASSWORD,
  });
  await client.connect();
  return client;
}

// Helper to safely close client
async function closeClient(client: any) {
  try {
    await client.end();
  } catch (error) {
    console.error("Error closing database connection:", error);
  }
}

// GET endpoint to fetch existing grading
export async function GET(request: NextRequest) {
  let client: any; // Declare outside try block

  try {
    client = await getDbClient(); // Move inside try block

    const { searchParams } = new URL(request.url);
    const benchmark_id = searchParams.get("benchmark_id");
    const task_id = searchParams.get("task_id");
    const run_number = searchParams.get("run_number");
    const tester_name = searchParams.get("tester_name");

    // Bulk fetch: only benchmark_id provided
    if (benchmark_id && !task_id && !run_number && !tester_name) {
      const query = `
        SELECT
          task_id,
          run_number,
          COUNT(*) as grading_count,
          array_agg(DISTINCT tester_name) as testers
        FROM benchmark_grading
        WHERE benchmark_id = $1
        GROUP BY task_id, run_number
      `;

      const result = await client.query(query, [benchmark_id]);

      // Convert to map for easy lookup
      const gradingMap: Record<string, { count: number; testers: string[] }> =
        {};
      for (const row of result.rows) {
        const key = `${row.task_id}_${row.run_number}`;
        // Add NaN check for safety
        const count = parseInt(row.grading_count);
        gradingMap[key] = {
          count: isNaN(count) ? 0 : count,
          testers: row.testers,
        };
      }

      return NextResponse.json({
        benchmark_id,
        gradings: gradingMap,
      });
    }

    // Single grading fetch: all parameters required
    if (!benchmark_id || !task_id || !run_number || !tester_name) {
      return NextResponse.json(
        { error: "Missing required parameters" },
        { status: 400 },
      );
    }

    const query = `
      SELECT * FROM benchmark_grading
      WHERE benchmark_id = $1 AND task_id = $2 AND run_number = $3 AND tester_name = $4
    `;

    const result = await client.query(query, [
      benchmark_id,
      task_id,
      parseInt(run_number),
      tester_name,
    ]);

    return NextResponse.json({
      exists: result.rows.length > 0,
      grading: result.rows[0] || null,
    });
  } catch (error) {
    console.error("Error fetching grading:", error);
    return NextResponse.json(
      { error: "Failed to fetch grading" },
      { status: 500 },
    );
  } finally {
    if (client) {
      // Only close if client exists
      await closeClient(client);
    }
  }
}

// POST with UPSERT
export async function POST(request: NextRequest) {
  let client: any; // Declare outside try block

  try {
    client = await getDbClient(); // Move inside try block

    const gradingData = await request.json();

    // UPSERT query
    const query = `
      INSERT INTO benchmark_grading (
        environment, tester_name, benchmark_id, task_id, run_number, tags,
        tabs_graded, accuracy_completeness_score, accuracy_cell_contents_score,
        accuracy_cell_placement_score, accuracy_comments, format_column_widths_score,
        format_alignment_score, format_decimal_places_score, format_colors_score,
        format_negative_numbers_score, format_thousands_separator_score, format_comments
      ) VALUES (
        $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18
      )
      ON CONFLICT (benchmark_id, task_id, run_number, tester_name)
      DO UPDATE SET
        environment = EXCLUDED.environment,
        tags = EXCLUDED.tags,
        tabs_graded = EXCLUDED.tabs_graded,
        accuracy_completeness_score = EXCLUDED.accuracy_completeness_score,
        accuracy_cell_contents_score = EXCLUDED.accuracy_cell_contents_score,
        accuracy_cell_placement_score = EXCLUDED.accuracy_cell_placement_score,
        accuracy_comments = EXCLUDED.accuracy_comments,
        format_column_widths_score = EXCLUDED.format_column_widths_score,
        format_alignment_score = EXCLUDED.format_alignment_score,
        format_decimal_places_score = EXCLUDED.format_decimal_places_score,
        format_colors_score = EXCLUDED.format_colors_score,
        format_negative_numbers_score = EXCLUDED.format_negative_numbers_score,
        format_thousands_separator_score = EXCLUDED.format_thousands_separator_score,
        format_comments = EXCLUDED.format_comments,
        updated_at = CURRENT_TIMESTAMP
      RETURNING item_id, (xmax = 0) AS inserted;
    `;

    const values = [
      gradingData.environment,
      gradingData.tester_name,
      gradingData.benchmark_id,
      gradingData.task_id,
      gradingData.run_number,
      JSON.stringify(gradingData.tags),
      gradingData.tabs_graded,
      gradingData.accuracy_completeness_score,
      gradingData.accuracy_cell_contents_score,
      gradingData.accuracy_cell_placement_score,
      gradingData.accuracy_comments,
      gradingData.format_column_widths_score,
      gradingData.format_alignment_score,
      gradingData.format_decimal_places_score,
      gradingData.format_colors_score,
      gradingData.format_negative_numbers_score,
      gradingData.format_thousands_separator_score,
      gradingData.format_comments,
    ];

    const result = await client.query(query, values);

    return NextResponse.json({
      success: true,
      item_id: result.rows[0].item_id,
      wasUpdate: !result.rows[0].inserted,
    });
  } catch (error) {
    console.error("Grading save error:", error);
    return NextResponse.json(
      {
        error: "Failed to save grading",
        message: error instanceof Error ? error.message : String(error),
      },
      { status: 500 },
    );
  } finally {
    if (client) {
      // Only close if client exists
      await closeClient(client);
    }
  }
}
