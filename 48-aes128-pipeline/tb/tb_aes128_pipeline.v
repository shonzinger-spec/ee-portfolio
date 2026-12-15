`timescale 1ns/1ps
module tb_aes128_pipeline;
    reg clk=0, reset=1, in_valid=0;
    reg [127:0] plaintext=0, key=128'h2b7e151628aed2a6abf7158809cf4f3c;
    wire out_valid;
    wire [127:0] ciphertext;
    reg [127:0] plain[0:4], keys[0:4], expected[0:4];
    integer sent=0, received=0, cycle_count=0, last_out_cycle=-1;
    aes128_pipeline dut(clk,reset,in_valid,plaintext,key,out_valid,ciphertext);
    always #5 clk=~clk;

    always @(posedge clk) begin
        cycle_count=cycle_count+1;
        if (reset) begin received=0; last_out_cycle=-1; end
        else if (out_valid) begin
            if (ciphertext !== expected[received])
                $fatal(1,"AES vector %0d mismatch: got %032h expected %032h",received,ciphertext,expected[received]);
            if (last_out_cycle >= 0 && cycle_count != last_out_cycle+1)
                $fatal(1,"pipeline failed one-block-per-cycle throughput");
            last_out_cycle=cycle_count;
            received=received+1;
        end
    end

    initial begin
        plain[0]=128'h6bc1bee22e409f96e93d7e117393172a;
        plain[1]=128'hae2d8a571e03ac9c9eb76fac45af8e51;
        plain[2]=128'h30c81c46a35ce411e5fbc1191a0a52ef;
        plain[3]=128'hf69f2445df4f9b17ad2b417be66c3710;
        plain[4]=128'h00112233445566778899aabbccddeeff;
        keys[0]=128'h2b7e151628aed2a6abf7158809cf4f3c;
        keys[1]=keys[0]; keys[2]=keys[0]; keys[3]=keys[0];
        keys[4]=128'h000102030405060708090a0b0c0d0e0f;
        expected[0]=128'h3ad77bb40d7a3660a89ecaf32466ef97;
        expected[1]=128'hf5d3d58503b9699de785895a96fdbaaf;
        expected[2]=128'h43b1cd7f598ece23881b00e3ed030688;
        expected[3]=128'h7b0c785e27e8ad3f8223207104725dd4;
        expected[4]=128'h69c4e0d86a7b0430d8cdb78070b4c55a;
        repeat(3) @(posedge clk);
        @(negedge clk); reset=0; in_valid=1;
        for (sent=0; sent<5; sent=sent+1) begin plaintext=plain[sent]; key=keys[sent]; @(negedge clk); end
        in_valid=0;
        wait(received==5);
        @(posedge clk); #1;
        if (out_valid) $fatal(1,"out_valid did not clear after valid input stream ended");
        $display("PASS: five AES-128 known-answer vectors across two keys, one block per cycle");
        $finish;
    end
    initial begin #5000; $fatal(1,"AES pipeline test timeout"); end
endmodule
