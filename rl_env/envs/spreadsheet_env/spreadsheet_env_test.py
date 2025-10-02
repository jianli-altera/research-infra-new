import asyncio

from rl_env.envs.spreadsheet_env import SpreadsheetEnv


async def test_spreadsheet_env():
    spreadsheet_env = SpreadsheetEnv(task_id="Task_3")
    success = await spreadsheet_env.setup(timeout_seconds=120)
    assert success
    # code = """async function execute() {
    #     const summary = await workbook.getSummary();
    #     console.log(summary);
    #     return summary;
    # }
    # """
    # result = await spreadsheet_env.execute_command(code)
    # print(result)
    task_definition = await spreadsheet_env.get_task_definition()
    print(task_definition)
    result = await spreadsheet_env.teardown()
    print(result)


if __name__ == "__main__":
    asyncio.run(test_spreadsheet_env())
