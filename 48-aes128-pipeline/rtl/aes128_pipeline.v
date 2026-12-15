`timescale 1ns/1ps
module aes128_pipeline(input clk, input reset, input in_valid,
    input [127:0] plaintext, input [127:0] key,
    output out_valid, output [127:0] ciphertext);
    function [7:0] rcon_value;
        input integer round_no;
        begin
            case (round_no)
                1:rcon_value=8'h01; 2:rcon_value=8'h02; 3:rcon_value=8'h04;
                4:rcon_value=8'h08; 5:rcon_value=8'h10; 6:rcon_value=8'h20;
                7:rcon_value=8'h40; 8:rcon_value=8'h80; 9:rcon_value=8'h1b;
                10:rcon_value=8'h36; default:rcon_value=8'h00;
            endcase
        end
    endfunction
    reg [127:0] state_pipe [0:10];
    reg [127:0] key_pipe [0:10];
    reg [10:0] valid_pipe;
    assign ciphertext=state_pipe[10];
    assign out_valid=valid_pipe[10];
    integer i;
    always @(posedge clk) begin
        if (reset) begin
            state_pipe[0]<=0; key_pipe[0]<=0; valid_pipe[0]<=0;
        end else begin
            state_pipe[0]<=plaintext ^ key;
            key_pipe[0]<=key;
            valid_pipe[0]<=in_valid;
        end
    end
    genvar g;
    generate for (g=0; g<10; g=g+1) begin: rounds
        wire [127:0] next_state, next_key;
        aes_round #(.RCON(rcon_value(g+1)), .FINAL_ROUND(g==9)) round_i(
            state_pipe[g],key_pipe[g],next_state,next_key);
        always @(posedge clk) begin
            if (reset) begin state_pipe[g+1]<=0; key_pipe[g+1]<=0; valid_pipe[g+1]<=0; end
            else begin
                state_pipe[g+1]<=next_state;
                key_pipe[g+1]<=next_key;
                valid_pipe[g+1]<=valid_pipe[g];
            end
        end
    end endgenerate
endmodule
